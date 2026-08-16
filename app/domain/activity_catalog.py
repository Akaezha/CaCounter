from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class ActivityCandidate:
    category: str
    title: str
    hint: str


ACTIVITY_CANDIDATES: list[ActivityCandidate] = [
    ActivityCandidate("cardio", "Walk with a weighted backpack", "brisk 10-minute walk carrying some extra weight"),
    ActivityCandidate("cardio", "Jog to a landmark", "easy jog to somewhere nearby and back"),
    ActivityCandidate("cardio", "Stairs instead of the lift", "a few trips up and down the stairs"),
    ActivityCandidate("cardio", "Skipping rope", "short bursts of skipping"),
    ActivityCandidate("strength", "Dumbbells at home", "a couple of sets with dumbbells or water bottles"),
    ActivityCandidate("strength", "Resistance band", "a few exercises with a resistance band"),
    ActivityCandidate("strength", "10 press-ups right now", "one quick set of press-ups"),
    ActivityCandidate("strength", "30-second plank", "a static core exercise"),
    ActivityCandidate("strength", "Chair squats", "a set of bodyweight squats"),
    ActivityCandidate("everyday", "Tidy up a room", "a quick tidy-up, staying on your feet"),
    ActivityCandidate("everyday", "Walk to the shop and back", "pop to the shop on foot instead of driving"),
    ActivityCandidate("everyday", "Dance to a couple of songs", "have a boogie to a track or two"),
    ActivityCandidate("social", "Walk with a mate", "a short walk and a chat"),
    ActivityCandidate("social", "Walk to the pub", "walk to the bar/café instead of grabbing a taxi"),
]
