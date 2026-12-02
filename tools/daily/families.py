"""Subject families: which kinds of subject the game already has plenty of, so new boards don't repeat them.

Brian (2026-12-02): "All the cats look the same. All the frogs look the same." The old "never reuse a name" rule let
the subject picker walk down a family through ever rarer species (Kodkod Kitten, Oncilla Kitten, ...) that look the
same at 40x40. So:
  - CLOSED families get no new plain-creature subjects at all.
  - SLOW families get at most one subject per proposed set.
  - Animal-in-a-role subjects ("Raccoon Mechanic") are the main new source. Any animal may take a role (a cat
    firefighter looks nothing like the other kittens), but each animal gets at most ROLES_PER_ANIMAL roles and each
    role at most ANIMALS_PER_ROLE animals, counted over roles.json in the queue repo.
"""
import os
import re

from common import QUEUE, load

ROLES = os.path.join(QUEUE, "roles.json")   # [{"name", "animal", "role"}] for every role subject ever proposed
ROLES_PER_ANIMAL = 2
ANIMALS_PER_ROLE = 3

# Role boards made before roles.json existed (approved or denied), so the caps count them too.
EARLIER_ROLES = [
    ("Yak Mountaineer", "yak", "mountaineer"), ("Mole Train Driver", "mole", "train driver"),
    ("Hippo Plumber", "hippo", "plumber"), ("Purple Dino Chef", "dinosaur", "chef"),
    ("Pirate Hamster", "hamster", "pirate"), ("Flamingo Lifeguard", "flamingo", "lifeguard"),
    ("Otter Sailor", "otter", "sailor"), ("Frog Knight", "frog", "knight"),
    ("Owl Librarian", "owl", "librarian"), ("Pufferfish Pilot", "pufferfish", "pilot"),
    ("Raccoon Mechanic", "raccoon", "mechanic"), ("Bulldog Garbage Hero", "bulldog", "garbage collector"),
    ("Koala Train Driver", "koala", "train driver"), ("Fennec Fox Explorer", "fennec fox", "explorer"),
    ("Puffin Sea Captain", "puffin", "sea captain"), ("Rooster Bandleader", "rooster", "bandleader"),
    ("Corgi Detective", "corgi", "detective"), ("Wolf Pup Ranger", "wolf", "ranger"),
    ("Shiba Samurai", "shiba", "samurai"), ("Badger Beekeeper", "badger", "beekeeper"),
    ("Orangutan Juggler", "orangutan", "juggler"), ("Cheetah Sprinter", "cheetah", "sprinter"),
    ("Opossum Nurse", "opossum", "nurse"), ("Elephant Painter", "elephant", "painter"),
]

# (family, what to tell the subject picker, regex over the name and description of a plain-creature subject)
CLOSED = [
    ("cats", "kittens, wild cats and big-cat cubs (lion, tiger, leopard, jaguar, lynx, serval, ...)",
     r"kitten|\bcats?\b|calico|tabby|lion cub|tiger cub|leopard|jaguar|cheetah|lynx|serval|ocelot|margay|caracal|"
     r"cougar|puma|panther|bobcat|manul"),
    ("frogs", "frogs and toads", r"frog|toad"),
    ("reptiles", "snakes, lizards, crocodiles, caimans, turtles and any reptile 'hatchling'",
     r"snake|\bboa\b|python|viper|adder|cobra|mamba|skink|lizard|gecko|iguana|chameleon|\bcroc|caiman|alligator|"
     r"komodo|monitor|turtle|tortoise|terrapin|hatchling"),
    ("hoofed young", "calves, fawns, foals, lambs, goat kids, piglets and antelope young",
     r"(?<!elephant )(?<!whale )(?<!rhino )(?<!hippo )(?<!giraffe )(?<!dolphin )(?<!manatee )\bcalf\b|fawn|foal|"
     r"\blamb\b|piglet|\bkid\b|antelope|gazelle|impala|springbok|steenbok|dik-dik|duiker|chamois|ibex"),
    ("canines", "fox, wolf, dog, jackal and coyote pups and kits",
     r"\bfox|wolf|puppy|\bdog\b|husky|corgi|dingo|jackal|coyote|dhole|beagle|terrier|retriever|shiba"),
    ("owls", "owls and owlets", r"\bowl"),
    ("sprites", "flower, berry, mushroom and tree 'sprites', 'blooms' and fairies",
     r"sprite|\bbloom\b|fairy|flower kid|mushroom kid"),
]
SLOW = [
    ("songbird chicks", "songbird, parrot and other bird chicks/fledglings",
     r"chick\b|fledgling|finch|warbler|bunting|tanager|sparrow|wren|parrot|parakeet|conure|lory|macaw|lorikeet"),
    ("monkeys", "monkeys, apes and lemurs",
     r"monkey|tamarin|marmoset|gorilla|orangutan|chimp|bonobo|baboon|lemur|sifaka|langur|lutung|macaque"),
    ("reef fish", "reef and aquarium fish", r"fish\b|angelfish|wrasse|tetra|goby|blenny|basslet|tang\b|damsel"),
    ("butterflies", "butterflies and moths", r"butterfly|\bmoth\b|swallowtail|admiral|longwing|\bblue\b$"),
]


def _family(text, table):
    text = text.lower()
    for fam, _, rx in table:
        if re.search(rx, text):
            return fam
    return None


def role_counts():
    """How many roles each animal has, and how many animals each role has, so far."""
    seen = {n.lower(): (a, r) for n, a, r in EARLIER_ROLES}
    for e in load(ROLES, []):
        seen[e["name"].lower()] = (e["animal"].lower(), e["role"].lower())
    animals, roles = {}, {}
    for a, r in seen.values():
        animals[a] = animals.get(a, 0) + 1
        roles[r] = roles.get(r, 0) + 1
    return animals, roles


def used_up():
    """Animals and roles at their caps (for the subject picker's prompt)."""
    animals, roles = role_counts()
    return (sorted(a for a, k in animals.items() if k >= ROLES_PER_ANIMAL),
            sorted(r for r, k in roles.items() if k >= ANIMALS_PER_ROLE))


def closed_text():
    return "\n".join(f"  - {say}" for _, say, _ in CLOSED)


def slow_text():
    return "\n".join(f"  - {say}" for _, say, _ in SLOW)


def keep(subjects):
    """The proposed subjects that fit the family rules, with the reason each other one was dropped."""
    animals, roles = role_counts()
    slow_used, out, dropped = set(), [], []
    for s in subjects:
        kind = s.get("kind", "creature")
        if kind == "role":
            a, r = s.get("animal", "").strip().lower(), s.get("role", "").strip().lower()
            if not a or not r:
                dropped.append((s["name"], "role subject without animal/role"))
                continue
            if animals.get(a, 0) >= ROLES_PER_ANIMAL:
                dropped.append((s["name"], f"{a} already has {animals[a]} roles"))
                continue
            if roles.get(r, 0) >= ANIMALS_PER_ROLE:
                dropped.append((s["name"], f"{r} already used {roles[r]} times"))
                continue
            animals[a] = animals.get(a, 0) + 1
            roles[r] = roles.get(r, 0) + 1
            out.append(s)
            continue
        # Names only: they carry the species, while descriptions say things like "leopard spots" on a fish.
        fam = _family(s["name"], CLOSED)
        if fam:
            dropped.append((s["name"], f"closed family: {fam}"))
            continue
        fam = kind != "fantasy" and _family(s["name"], SLOW)   # a "Griffin Chick" isn't a songbird
        if fam:
            if fam in slow_used:
                dropped.append((s["name"], f"second {fam} in one set"))
                continue
            slow_used.add(fam)
        out.append(s)
    return out, dropped


def record_roles(subjects):
    """Add the set's role subjects to roles.json (in the queue repo); returns True if it changed."""
    new = [dict(name=s["name"], animal=s["animal"].strip().lower(), role=s["role"].strip().lower())
           for s in subjects if s.get("kind") == "role"]
    if not new:
        return False
    from common import save
    have = load(ROLES, [])
    names = {e["name"].lower() for e in have}
    save(ROLES, have + [e for e in new if e["name"].lower() not in names], indent=0)
    return True
