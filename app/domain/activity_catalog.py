from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
class ActivityCandidate:
    category: str
    title: str
    hint: str


ACTIVITY_CANDIDATES: list[ActivityCandidate] = [
    ActivityCandidate("cardio", "Прогулка с рюкзаком", "быстрая ходьба с утяжелением 10 минут"),
    ActivityCandidate("cardio", "Пробежка до ориентира", "лёгкая пробежка до заметного места и обратно"),
    ActivityCandidate("cardio", "Лестница вместо лифта", "несколько заходов вверх-вниз по лестнице"),
    ActivityCandidate("cardio", "Скакалка", "прыжки на скакалке короткими подходами"),
    ActivityCandidate("strength", "Гантели дома", "пара подходов с гантелями или бутылками воды"),
    ActivityCandidate("strength", "Резинка для фитнеса", "упражнения с резиновым эспандером"),
    ActivityCandidate("strength", "10 отжиманий прямо сейчас", "один быстрый подход отжиманий"),
    ActivityCandidate("strength", "Планка 30 секунд", "статическое упражнение на пресс"),
    ActivityCandidate("strength", "Приседания у стола", "подход приседаний без веса"),
    ActivityCandidate("everyday", "Уборка в комнате", "быстрая уборка/разбор вещей в движении"),
    ActivityCandidate("everyday", "Поход за продуктами пешком", "дойти до магазина и обратно пешком"),
    ActivityCandidate("everyday", "Танцы под любимый трек", "потанцевать под одну-две песни"),
    ActivityCandidate("social", "Прогулка с другом", "короткая прогулка с разговором"),
    ActivityCandidate("social", "Поход в бар пешком", "дойти до бара/кафе пешком вместо такси"),
]
