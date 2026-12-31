"""Original learning material. Learning language and interface locale are independent."""

from .models import Account, Profile

PACKS = {
    "es": dict(
        name="Spanish",
        native="Español",
        dir="ltr",
        script="Latin",
        greeting="¡Hola",
        dialects=[
            ["es-MX", "Mexico"],
            ["es-PR", "Puerto Rico"],
            ["es-CO", "Colombia"],
            ["es-AR", "Argentina"],
            ["es-ES", "Spain"],
            ["es-CL", "Chile"],
            ["es-PE", "Peru"],
        ],
        sounds="Keep the five vowel sounds clear. In Caribbean speech, syllable-final s may soften.",
        prompt="Accept seseo, voseo and regional vocabulary. Use the preferred variety.",
        culture=[
            [
                "es-PR",
                "La guagua",
                "Voy en guagua a la playa. El viaje dura veinte minutos.",
                "How is the speaker travelling?",
                "By bus",
                "By train",
                "On foot",
                "In Puerto Rico, guagua can mean bus. In Chile it can refer to a baby.",
            ],
            [
                "es-MX",
                "¿Me echas la mano?",
                "Me faltan dos sillas. ¿Me echas la mano para traerlas?",
                "What is requested?",
                "Help moving chairs",
                "Directions",
                "A meal",
                "Echar la mano means to lend a hand.",
            ],
            [
                "es-AR",
                "Una charla",
                "Che, ¿vos querés tomar un mate en la plaza?",
                "Where will they meet?",
                "In the square",
                "At work",
                "At home",
                "Vos querés is common in the Río de la Plata. Mate is often shared.",
            ],
            [
                "es-CO",
                "Tinto",
                "En la cafetería pedí un tinto sin azúcar y una arepa.",
                "What did the narrator order to drink?",
                "Black coffee",
                "Tea",
                "Milk",
                "In Colombia, tinto commonly means black coffee.",
            ],
            [
                "es-ES",
                "Una tapa",
                "Quedamos a las ocho para ir de tapas con mis vecinos.",
                "Who is joining?",
                "Neighbours",
                "Relatives",
                "Colleagues",
                "Ir de tapas means going out for small dishes.",
            ],
            [
                "es-CL",
                "Al tiro",
                "Te mando la dirección al tiro, antes de salir.",
                "When will the address be sent?",
                "Right away",
                "Next week",
                "After returning",
                "Al tiro is a colloquial way to say right away.",
            ],
            [
                "es-PE",
                "Una causa",
                "Mi causa me invitó a jugar fútbol el sábado.",
                "Who invited the speaker?",
                "A friend",
                "A coach",
                "A stranger",
                "Causa can mean a friend in informal Peruvian speech. It is also a potato dish.",
            ],
        ],
    ),
    "he": dict(
        name="Hebrew",
        native="עברית",
        dir="rtl",
        script="Hebrew",
        greeting="שלום",
        dialects=[["he-IL", "Israel"]],
        sounds="Many words stress the last syllable. Listen for exceptions such as בוקר.",
        prompt="Use modern Israeli Hebrew. Accept unpointed text and valid gender alternatives.",
        culture=[
            [
                "he-IL",
                "על הדרך",
                "אני קונה לחם על הדרך הביתה.",
                "When is the bread bought?",
                "On the way home",
                "At dawn",
                "After dinner",
                "על הדרך can describe a stop made along the way.",
            ]
        ],
    ),
}


def account(user):
    if not hasattr(user, "_studio"):
        user._studio = Account.objects.get_or_create(user=user)[0]
    return user._studio


def language(user):
    return account(user).language


def track(user):
    return Profile.objects.get_or_create(user=user, language=language(user))[0]


def pack(user):
    return PACKS[language(user)]


def owned(user):
    return {"user": user, "language": language(user)}


HEBREW_WORDS = [
    ("שלום", "hello"),
    ("תודה", "thank you"),
    ("מים", "water"),
    ("לחם", "bread"),
    ("בית", "house"),
    ("ספר", "book"),
    ("רכבת", "train"),
    ("חבר", "friend"),
    ("חברה", "friend"),
    ("חלב", "milk"),
    ("אור", "light"),
    ("מחר", "tomorrow"),
    ("אתמול", "yesterday"),
    ("היום", "today"),
    ("חדש", "new"),
    ("עיר", "city"),
    ("ים", "sea"),
    ("חוף", "beach"),
    ("איפה", "where"),
    ("למה", "why"),
    ("זמן", "time"),
    ("עכשיו", "now"),
]


# Each record contains a guided grammar task, communicative objective, and explanation.
def scene(level, topic, passage, question, correct, other, phrase, answer, task, tip):
    return dict(
        id="unit-" + str(level) + "-" + topic,
        level=level,
        topic=topic,
        passage=passage,
        question=question,
        correct=correct,
        others=other,
        phrase=phrase,
        answer=answer,
        task=task,
        tip=tip,
    )


STARTERS = [
    scene(
        0,
        "Greetings",
        "Hola. Soy Luna.",
        "¿Cómo se llama?",
        "Luna",
        ["Eva", "Ana"],
        "___, soy Luna. (Hello)",
        ["Hola"],
        "Say hello and introduce yourself.",
        "Use soy with your name. Yo is optional.",
    ),
    scene(
        0,
        "Simple requests",
        "Agua, por favor.",
        "¿Qué pide?",
        "Agua",
        ["Café", "Té"],
        "Agua, por ___.",
        ["favor"],
        "Ask politely for water.",
        "Add por favor to a request.",
    ),
]
HEBREW = [
    scene(
        0,
        "First words",
        "שלום, אני נועה.",
        "מי אני?",
        "נועה",
        ["דן", "טל"],
        "___, אני נועה. (Hello)",
        ["שלום"],
        "Greet a friend.",
        "Read from right to left. Use אני for I.",
    ),
    scene(
        1,
        "Identity",
        "אני דן. אני גר בחיפה.",
        "איפה דן גר?",
        "בחיפה",
        ["ביפו", "בעכו"],
        "אני ___ בחיפה. (live, masculine)",
        ["גר"],
        "Say where you live.",
        "Use ב before the name of a city.",
    ),
    scene(
        2,
        "Yesterday",
        "אתמול נסענו ברכבת לעכו.",
        "איך נסענו?",
        "ברכבת",
        ["ברכב", "באוטובוס"],
        "אתמול ___ לעכו. (we travelled)",
        ["נסענו"],
        "Describe yesterday’s trip.",
        "The past tense ending נו indicates we.",
    ),
    scene(
        3,
        "Future plans",
        "אם יהיה חם מחר, נלך לים.",
        "לאן נלך אם יהיה חם?",
        "לים",
        ["לעבודה", "לבית הספר"],
        "מחר ___ לים. (we will go)",
        ["נלך"],
        "Explain a plan that depends on the weather.",
        "Use the prefix נ for the first person plural future.",
    ),
    scene(
        4,
        "Concession",
        "למרות הגשם יצאנו לטיול ברגל.",
        "מה עשינו למרות הגשם?",
        "טיילנו",
        ["נשארנו בבית", "ישנו"],
        "___ הגשם יצאנו. (despite)",
        ["למרות", "חרף"],
        "Describe overcoming a difficulty.",
        "למרות precedes a noun. למרות ש introduces a clause.",
    ),
    scene(
        5,
        "Counterfactual",
        "אילו ידעתי על השביתה, הייתי נשאר בבית.",
        "מה משתמע?",
        "לא ידעתי מראש",
        ["ידעתי מראש", "אין שביתה"],
        "אילו ידעתי, ___ נשאר. (I would have stayed)",
        ["הייתי"],
        "Explain a missed opportunity.",
        "אילו plus past tense sets up an unreal condition.",
    ),
    scene(
        6,
        "Understatement",
        "בלשון המעטה, ההצעה לא עוררה התלהבות בקרב חברי הוועדה.",
        "מה נרמז?",
        "הייתה התנגדות",
        ["הייתה הסכמה", "הוועדה התפזרה"],
        "בלשון ___, לא שמחתי. (to put it mildly)",
        ["המעטה"],
        "Express sharp criticism through understatement.",
        "בלשון המעטה signals that the actual reaction was stronger.",
    ),
]
