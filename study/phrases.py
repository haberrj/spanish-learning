"""Original Spanish material for the phrase trainer, independent of the legacy word list.

Each row has a target expression, its sense here, a spoken example and an
English equivalent of the whole utterance. Keep fields safe for Anki TSV.
"""

SPANISH = {
    "Conversation": [
        (
            "más despacio",
            "more slowly",
            "¿Puedes hablar un poco más despacio?",
            "Can you speak a little more slowly?",
        ),
        ("otra vez", "again", "¿Lo puedes decir otra vez?", "Can you say it again?"),
        (
            "querer decir",
            "to mean",
            "¿Qué quiere decir esa palabra?",
            "What does that word mean?",
        ),
        (
            "dar un ejemplo",
            "to give an example",
            "¿Me das un ejemplo?",
            "Can you give me an example?",
        ),
        (
            "un momento",
            "a moment",
            "Dame un momento para pensar.",
            "Give me a moment to think.",
        ),
        (
            "acordarse de",
            "to remember",
            "No me acuerdo del nombre.",
            "I don't remember the name.",
        ),
        (
            "quedar claro",
            "to be clear",
            "Ahora me queda claro.",
            "Now it's clear to me.",
        ),
        (
            "cambiar de tema",
            "to change the subject",
            "¿Cambiamos de tema?",
            "Shall we change the subject?",
        ),
    ],
    "Getting around": [
        (
            "la parada",
            "the stop",
            "¿Dónde está la parada del autobús?",
            "Where is the bus stop?",
        ),
        (
            "la esquina",
            "the corner",
            "Te espero en la esquina.",
            "I'll wait for you on the corner.",
        ),
        ("a pie", "on foot", "Podemos ir a pie.", "We can walk there."),
        (
            "la salida",
            "the exit",
            "La salida está a la derecha.",
            "The exit is on the right.",
        ),
        (
            "cruzar",
            "to cross",
            "Hay que cruzar la calle.",
            "We have to cross the street.",
        ),
        (
            "bajarse",
            "to get off",
            "Me bajo en la próxima estación.",
            "I'm getting off at the next station.",
        ),
        (
            "tardar",
            "to take time",
            "¿Cuánto tardamos en llegar?",
            "How long will it take us to get there?",
        ),
        (
            "de regreso",
            "on the way back",
            "Compré pan de regreso a casa.",
            "I bought bread on the way home.",
        ),
    ],
    "Eating out": [
        (
            "la mesa",
            "the table",
            "¿Tienen una mesa para dos?",
            "Do you have a table for two?",
        ),
        (
            "sin hielo",
            "without ice",
            "Agua sin hielo, por favor.",
            "Water without ice, please.",
        ),
        (
            "picar",
            "to be spicy",
            "¿Pica mucho esta salsa?",
            "Is this salsa very spicy?",
        ),
        ("probar", "to try", "Quiero probar la sopa.", "I want to try the soup."),
        (
            "compartir",
            "to share",
            "¿Compartimos un postre?",
            "Shall we share a dessert?",
        ),
        (
            "para llevar",
            "to go",
            "Un café para llevar, por favor.",
            "A coffee to go, please.",
        ),
        (
            "la cuenta",
            "the bill",
            "¿Nos trae la cuenta, por favor?",
            "Could you bring us the bill, please?",
        ),
        (
            "por separado",
            "separately",
            "¿Podemos pagar por separado?",
            "Can we pay separately?",
        ),
    ],
    "Making plans": [
        (
            "tener ganas de",
            "to feel like",
            "Tengo muchas ganas de salir.",
            "I really feel like going out.",
        ),
        ("hacer falta", "to need", "Me hace falta más tiempo.", "I need more time."),
        (
            "quedar en",
            "to agree to",
            "Quedamos en vernos el viernes.",
            "We agreed to meet on Friday.",
        ),
        (
            "venir bien",
            "to suit someone",
            "¿Te viene bien mañana?",
            "Does tomorrow work for you?",
        ),
        (
            "en vez de",
            "instead of",
            "¿Vamos el lunes en vez del martes?",
            "Shall we go on Monday instead of Tuesday?",
        ),
        (
            "avisar",
            "to let someone know",
            "Te aviso cuando llegue.",
            "I'll let you know when I arrive.",
        ),
        (
            "pasar por",
            "to pick up",
            "Paso por ti a las ocho.",
            "I'll pick you up at eight.",
        ),
        (
            "dejar para",
            "to put off until",
            "Mejor lo dejamos para mañana.",
            "Let's leave it until tomorrow.",
        ),
    ],
    "Everyday routines": [
        (
            "despertarse",
            "to wake up",
            "Me desperté antes de las siete.",
            "I woke up before seven.",
        ),
        ("darse prisa", "to hurry", "Tenemos que darnos prisa.", "We have to hurry."),
        (
            "acabar de",
            "to have just done something",
            "Acabo de volver del trabajo.",
            "I just got back from work.",
        ),
        (
            "seguir haciendo algo",
            "to keep doing something",
            "Sigo aprendiendo español.",
            "I'm still learning Spanish.",
        ),
        (
            "andar buscando",
            "to be looking around for",
            "Ando buscando mis llaves.",
            "I'm looking for my keys.",
        ),
        (
            "ir mejorando",
            "to get better gradually",
            "Mi español va mejorando.",
            "My Spanish is getting better little by little.",
        ),
        (
            "de vez en cuando",
            "once in a while",
            "De vez en cuando salgo a bailar.",
            "Once in a while I go out dancing.",
        ),
        (
            "quedarse dormido",
            "to fall asleep",
            "Mi hermano se quedó dormido en el sofá.",
            "My brother fell asleep on the couch.",
        ),
    ],
    "At the market": [
        (
            "el puesto",
            "the market stall",
            "Ese puesto vende fruta fresca.",
            "That stall sells fresh fruit.",
        ),
        (
            "el precio",
            "the price",
            "¿Cuál es el precio por kilo?",
            "What's the price per kilo?",
        ),
        ("maduro", "ripe", "¿Estos mangos están maduros?", "Are these mangoes ripe?"),
        (
            "medio kilo",
            "half a kilo",
            "Quisiera medio kilo de tomates.",
            "I'd like half a kilo of tomatoes.",
        ),
        (
            "quedar",
            "to be left",
            "¿Le quedan naranjas?",
            "Do you have any oranges left?",
        ),
        ("la bolsa", "the bag", "Traje mi propia bolsa.", "I brought my own bag."),
        (
            "en efectivo",
            "in cash",
            "Voy a pagar en efectivo.",
            "I'm going to pay in cash.",
        ),
        ("el cambio", "the change", "Aquí tiene su cambio.", "Here's your change."),
    ],
}
