#!/usr/bin/env bash
# Original https://github.com/orhun/git-cliff/blob/main/release.sh
set -e

REPO_NAME=ercs-backend
DEFAULT_BRANCH=develop
# Changelog is generated from this commit onwards (currently the repo's root commit).
# Move it forward if older history is ever archived.
START_COMMIT="14996ec631caccb48531e91c76b2a14a3eda8dad"


RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_success() {
    echo -e "${GREEN}$1${NC}"
}

log_error() {
    echo -e "${RED}$1${NC}"
}

log_warning() {
    echo -e "${YELLOW}$1${NC}"
}

if [ -z "$GITHUB_TOKEN" ]; then
  log_warning "GITHUB_TOKEN not set: GitHub PR/contributor info may be rate-limited or missing."
fi

if ! command -v git-cliff &>/dev/null; then
  log_error "git-cliff is not installed."
  log_error "Follow the instruction from https://git-cliff.org/docs/installation/"
  exit 1
fi

BASE_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$BASE_DIR"

if [ ! -e .git ]; then
    log_error "Detected '$REPO_NAME' as a git submodule"
    log_error "Please run this script in a standalone '$REPO_NAME' repository"
    exit 1
fi

current_branch=$(git symbolic-ref --short HEAD 2>/dev/null)
if [ "$current_branch" != "$DEFAULT_BRANCH" ]; then
    log_warning "You are on branch '${current_branch}', not '${DEFAULT_BRANCH}'."
    read -p "Proceed anyway? Y to confirm: " confirm
    if [[ "$confirm" != "Y" ]]; then
        log_error "Aborted by user."
        exit 1
    fi
fi


echo "Existing tags:"
git for-each-ref --sort=-creatordate --format '- %(refname:short)' refs/tags | head -n 10
echo

read -p "Enter new version tag (e.g. v1.2.3, v1.2.3-dev0): " version_tag

# Trim leading/trailing whitespace
version_tag=$(echo "$version_tag" | xargs)

if [ -z "$version_tag" ]; then
    log_error "No version tag provided."
    exit 1
fi

SEMVER_REGEX='^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$'
if [[ "$version_tag" =~ $SEMVER_REGEX ]]; then
  log_success "Valid SemVer: $version_tag"
else
  log_error "Invalid SemVer: \"$version_tag\""
  exit 1
fi

# Define your cleanup or final function
exit_message() {
    log_warning "-----------------"
    log_warning "If you aren't happy with these changes, try again with"
    log_warning "git reset --soft HEAD~1"
    log_warning "git tag -d $version_tag"
}

if git rev-parse -q --verify "refs/tags/$version_tag" >/dev/null; then
    log_error "Tag $version_tag already exists."
    exit 1
fi

echo "Preparing $version_tag..."
# update the version
msg="# managed by release.sh"
sed -E -i "s/^version = .* $msg$/version = \"${version_tag#v}\"  $msg/" "./pyproject.toml"
uv lock
git add ./pyproject.toml ./uv.lock

sed -E -i "s/^version: .* $msg$/version: ${version_tag#v}-SET-BY-CICD  $msg/" "./helm/Chart.yaml"
git add ./helm/Chart.yaml

# update the changelog
git-cliff "$START_COMMIT..HEAD" --config cliff.toml --tag "$version_tag" > CHANGELOG.md
git add CHANGELOG.md
git commit -m "chore(release): prepare for $version_tag"
trap exit_message EXIT
git show --stat

# generate a changelog for the tag message
export GIT_CLIFF_TEMPLATE="\
    {% for group, commits in commits | group_by(attribute=\"group\") %}
    {{ group | upper_first }}\
    {% for commit in commits %}
        - {% if commit.breaking %}(breaking) {% endif %}{{ commit.message | upper_first }} ({{ commit.id | truncate(length=7, end=\"\") }})\
    {% endfor %}
    {% endfor %}"
changelog=$(git-cliff "$START_COMMIT..HEAD" --config cliff.toml --unreleased --strip all)

# create an annotated tag
git tag "$version_tag" -m "Release $version_tag" -m "$changelog"
git show --no-patch "$version_tag"
log_success "Done!"
log_success "Next steps:"
log_success "1. Push this branch and open a PR to '$DEFAULT_BRANCH'"
log_success "2. Merge it using a merge commit (squash/rebase would leave the tag outside '$DEFAULT_BRANCH')"
log_success "3. Push the tag (git push origin $version_tag)"
