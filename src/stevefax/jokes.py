"""Jokes and riddles for page 476, whose answers stay hidden until you press Reveal.

stevefax writes the page itself, like the horoscopes: no feed and nothing to set up. Each day takes
the next few from the lists below, so everyone sees the same ones all day and none comes round again
until the rest have had a turn.
"""

from datetime import date

PAGES = 3
JOKES = [
    ("Why did the kettle get the job?", "It was the only one that never boiled over at the interview."),
    ("What do you call a dinosaur that's asleep?", "A dino-snore."),
    ("Why don't clocks ever go hungry?", "They always go back four seconds."),
    ("What did the big chimney say to the little chimney?", "You're too young to smoke."),
    ("Why was the broom late?", "It overswept."),
    ("What do you get if you cross a sheep with a trampoline?", "A woolly jumper."),
    ("Why did the biscuit go to the doctor?", "It was feeling crumbly."),
    ("How does the moon cut its hair?", "Eclipse it."),
    ("Why can't your nose be twelve inches long?", "Because then it would be a foot."),
    ("What do you call a bear with no teeth?", "A gummy bear."),
    ("Why did the robot go on holiday?", "To recharge its batteries."),
    ("What's a wizard's best subject?", "Spelling."),
    ("Why did the duck cross the playground?", "To get to the other slide."),
    ("What do you call a snowman in July?", "A puddle."),
    ("Why did the television go to the optician?", "It had lost its picture."),
    ("What's orange and sounds like a parrot?", "A carrot."),
    ("Why are ghosts bad at telling lies?", "You can see right through them."),
    ("What did the wall say to the other wall?", "Meet you at the corner."),
    ("Why did the computer sneeze?", "It had a virus."),
    ("What do you call a sleeping bull?", "A bulldozer."),
    ("Why did the pirate buy an eye patch?", "He couldn't afford an iPad."),
    ("What did the sea say to the beach?", "Nothing. It just waved."),
    ("Why did the scarecrow win a prize?", "He was outstanding in his field."),
    ("What do you give a sick lemon?", "Lemon aid."),
    ("Why did the bicycle fall over?", "It was two-tyred."),
    ("What do elves learn at school?", "The elf-abet."),
    ("Why is page 100 always in charge?", "It keeps an index finger on everything."),
    ("What did the remote say to the sofa?", "Stop hiding me. I'm losing control."),
    ("What do you call a fish in a bow tie?", "Sofishticated."),
    ("Why did the sock go to the police?", "Its other half was missing."),
]
RIDDLES = [
    ("What gets wetter the more it dries?", "A towel."),
    ("What has hands but can't clap?", "A clock."),
    ("What has to be broken before you can use it?", "An egg."),
    ("I'm tall when I'm young and short when I'm old. What am I?", "A candle."),
    ("What can you catch but never throw?", "A cold."),
    ("What has one eye but can't see?", "A needle."),
    ("What goes up when the rain comes down?", "An umbrella."),
    ("The more you take, the more you leave behind. What are they?", "Footsteps."),
    ("What has a neck but no head?", "A bottle."),
    ("What belongs to you, but other people use it more?", "Your name."),
    ("What has lots of keys but opens no doors?", "A piano."),
    ("What fills a room but takes up no space?", "Light."),
    ("What goes round the world but stays in a corner?", "A stamp."),
    ("What has teeth but never eats?", "A comb."),
    ("What can travel up a chimney down, but not down a chimney up?", "An umbrella."),
]


def today(day: date) -> list[list[tuple[str, str, str]]]:
    """The day's subpages: two jokes and a riddle on each, as (kind, question, answer)."""
    n = day.toordinal()
    out = []
    for i in range(PAGES):
        j, r = (n * 2 * PAGES + 2 * i) % len(JOKES), (n * PAGES + i) % len(RIDDLES)
        out.append([("joke", *JOKES[j]), ("riddle", *RIDDLES[r]), ("joke", *JOKES[j + 1])])
    return out
