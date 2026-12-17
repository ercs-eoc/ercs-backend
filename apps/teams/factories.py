from factory.declarations import Sequence, SubFactory
from factory.django import DjangoModelFactory

from apps.geo.factories import RegionFactory

from .models import Team, TeamMember


class TeamFactory(DjangoModelFactory[Team]):
    name = Sequence(lambda n: f"Team {n}")

    class Meta:  # type: ignore[misc]
        model = Team


class TeamMemberFactory(DjangoModelFactory[TeamMember]):
    team = SubFactory(TeamFactory)
    name = Sequence(lambda n: f"Member {n}")
    position = "Lead"
    email = Sequence(lambda n: f"member-{n}@example.com")
    sex = TeamMember.Sex.MALE
    region = SubFactory(RegionFactory)

    class Meta:  # type: ignore[misc]
        model = TeamMember
