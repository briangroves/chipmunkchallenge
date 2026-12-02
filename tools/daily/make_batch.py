#!/usr/bin/env python3
"""Daily batch: pick new subjects, generate pictures, turn them into boards, judge them, and send the best to the
Board Reviewer app (the private queue repo).

    tools/.venv/bin/python tools/daily/make_batch.py [--date 2026-11-12] [--subjects 10] [--seeds 6] [--dry-run]

Steps (each one resumes if a run was stopped part way, keyed by date under STATE/runs/<date>/):
  1. Claude proposes `subjects_per_day` subjects in the style of Brian's 5-star boards, none used before, about half
     of them animals in a job or costume; families.py drops any from families the game already has plenty of.
  2. gen_images.py makes `seeds` pictures of each on this Mac (Z-Image-Turbo, ~1 min each).
  3. scene_to_board converts them; boards whose subject is cut off or tiny are dropped.
  4. The judge (calibrated to Brian's ratings) rates each; the best `per_subject` per subject with at least
     `min_stars` go to queue.json in the queue repo.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys

from common import CFG, QUEUE, ROOT, RUNS, TOOLS, ensure_clone, load, log, push, save

sys.path.insert(0, TOOLS)

PROPOSE = """You choose subjects for a kids' puzzle game. Each subject becomes a 40x40 pixel-art picture: a cartoon
illustration is generated, then shrunk to 40x40 blocks in a 19-color palette.

What the designer approves: a cute, chubby, full-body character with a big friendly face and big eyes, bright
saturated colors with darker shading, a thick black outline, and a busy, colorful backdrop that suits it. What he
denies: flat colors, bland one-color backdrops, faces that are hard to read, subjects that don't look like their
name, and subjects that look like boards the game already has.

The game already has hundreds of boards of wild baby animals, and many now look alike at 40x40: the 17th kitten
looks like the other 16 in a different color. So propose {n} NEW subjects in this mix:

1. About HALF: an animal dressed for a job, sport, hobby or costume, standing upright like a person. The designer's
   favorites are like this: Hippo Plumber, Raccoon Mechanic, Owl Librarian, Otter Sailor, Corgi Detective, Shiba
   Samurai, Opossum Nurse, Yak Mountaineer. The outfit and hat tell the story and change the shape and colors, so
   each one looks new. Pick an animal with a clear, recognizable head (any animal, including cats, dogs and frogs)
   and a role from trades (plumber, electrician, firefighter, baker, beekeeper, lighthouse keeper, blacksmith,
   carpenter, gardener, mail carrier), adventure (astronaut, deep-sea diver, pirate captain, archaeologist, cowboy,
   knight, explorer), sports (hockey goalie, surfer, skier, baseball catcher, ballerina, sumo wrestler, boxer),
   performers (rock guitarist, DJ, magician, opera singer, drummer, painter) or anything similar. Keep it readable:
   full body, big face, a bold colorful outfit with darker shading, and at most one SMALL tool held close to the
   body (a wrench, a whisk, a torch); never a vehicle, a big machine, or a prop bigger than the head. The backdrop is
   the workplace or venue (a bakery counter with bread loaves, a firehouse with a red door and a ladder, a ship's
   deck with a sail and waves, an ice rink with nets).
   Mix the animals widely: no two in a set share an animal or a role. Don't use these animals, which already have
   their share of roles: {animals_full}. Don't use these roles again: {roles_full}.
{season}
2. A FEW (2-3 per 20): a baby fantasy creature with a cute face (griffin chick, jackalope, kirin foal, baby sea
   serpent, yeti cub, little gnome, baby hippogriff, ...), each with a strong, unusual shape and rich colors.

3. The REST: real creatures with a body shape the game doesn't have yet. Do NOT propose any of these families,
   which the game has plenty of:
{closed}
   At most ONE from each of these families in the whole set:
{slow}
   Good directions: unusual shapes (pangolin, armadillo, aardvark, platypus, tapir, okapi, anteater, sea slug,
   mantis shrimp, seahorse, narwhal, walrus, puffin, pelican, hedgehog, porcupine, beaver, mole, bat), insects
   other than butterflies, and sea creatures other than reef fish. The scene is the creature's real home:
   underwater for sea life, ice and snow for arctic animals, jungle for rainforest animals. Never a sea creature
   among trees.

For every subject:
- One main character, big and centered.
- Rich color with darker shading on the subject, and a backdrop with several medium-sized, shaded features rather
  than one big empty area: big flat areas of one color make dull boards.
- The subject's colors must stand out from the scene; avoid mostly-one-color subjects.
Vary colors across the set. Never reuse or closely repeat these existing names: {used}.

For each give:
- name: 1-3 words, Title Case, what the board is called in the game (e.g. "Raccoon Mechanic", "Red Panda")
- kind: "role" for an animal in a job/sport/hobby/costume, "fantasy" for a fantasy creature, else "creature"
- animal: the animal, lowercase (e.g. "raccoon"); for fantasy and creature subjects the creature
- role: the job, sport, hobby or costume, lowercase (e.g. "mechanic"); "" unless kind is "role"
- thing: a vivid one-line description for the image generator: a cute, chubby, full-body {{subject}} with a friendly
  face, its pose, its outfit if any, and its main colors (with darker shading), e.g. "a chubby cartoon raccoon
  mechanic standing and grinning, a bright blue overall with a red cap and a small silver wrench in one paw, gray fur
  with a black eye mask and a ringed tail"
- scene: 3-4 big, simple backdrop features that suit it and contrast with its colors, e.g. "a red garage door, a
  tire stack, a pegboard of tools, a checkered floor"."""

# A seasonal theme for some of the role subjects, by month, so the feed has something timely.
SEASONS = {
    1: "snow and New Year: skier, snowboarder, ice skater, snowman builder, New Year party host",
    2: "Valentine's Day and winter sports: valentine mail carrier, chocolatier, hockey player, figure skater",
    3: "spring and St. Patrick's Day: gardener planting seeds, kite flyer, leprechaun costume, rain-boots puddle jumper",
    4: "spring rain and Easter: egg painter, umbrella and raincoat, bird watcher, florist",
    5: "spring sports and outdoors: baseball player, soccer goalie, camper, fisherman",
    6: "summer: lifeguard, surfer, ice cream vendor, scuba diver, beach sandcastle builder",
    7: "summer and fireworks: marching band drummer, camp counselor, kayaker, park ranger",
    8: "late summer: county fair judge, farmer, tennis player, sailor",
    9: "back to school and fall: teacher, school crossing guard, football player, apple picker",
    10: "Halloween costumes: witch, wizard, vampire, pirate, mummy, superhero, pumpkin carver",
    11: "harvest and Thanksgiving: farmer with a pumpkin, pie baker, autumn hiker, harvest festival fiddler",
    12: "winter holidays: Santa's elf, toy maker, snowball fighter, hot cocoa vendor, ice fisher, caroler",
}

SCHEMA = {
    "type": "object",
    "properties": {"subjects": {"type": "array", "items": {
        "type": "object",
        "properties": {"name": {"type": "string"}, "kind": {"type": "string", "enum": ["role", "fantasy", "creature"]},
                       "animal": {"type": "string"}, "role": {"type": "string"},
                       "thing": {"type": "string"}, "scene": {"type": "string"}},
        "required": ["name", "kind", "animal", "role", "thing", "scene"], "additionalProperties": False}}},
    "required": ["subjects"],
    "additionalProperties": False,
}


def used_names():
    """Every board name in the game plus every subject the pipeline has tried."""
    res = os.path.join(ROOT, "Engine/Sources/ChipmunkEngine/Resources")
    names = set()
    for f in ("levels.json", "boards.json"):
        d = load(os.path.join(res, f), {})
        for p in d.get("packs", []):
            names.update(L["name"] for L in p["levels"])
        names.update(L["name"] for L in d.get("levels", []) + d.get("mining", []))
        names.update(R["name"] for R in d.get("replace", {}).values())
    names.update(load(os.path.join(QUEUE, "tried.json"), []))
    return names


def propose(n, used, month=None):
    """n new subjects that pass the family rules (families.py). Claude is asked for a few extra, since some get
    dropped for being in a full family or reusing an animal or role."""
    import families
    from feedback import for_subjects
    month = month or datetime.date.today().month
    animals_full, roles_full = families.used_up()
    season = (f"   This month, make about a third of the role subjects fit the season: {SEASONS[month]}.\n"
              if month in SEASONS else "")
    prompt = PROPOSE.format(n=n + 6, used=", ".join(sorted(used)), animals_full=", ".join(animals_full) or "none",
                            roles_full=", ".join(roles_full) or "none", season=season,
                            closed=families.closed_text(), slow=families.slow_text()) + for_subjects()
    if os.environ.get("CHIPMUNK_CLAUDE") != "api":  # Brian's Claude account (claude_cli.py) unless told otherwise
        import claude_cli
        out = claude_cli.ask([{"type": "text", "text": prompt}], SCHEMA)["subjects"]
    else:
        out = propose_api(prompt)
    low = {u.lower() for u in used}
    seen, fresh = set(), []
    for s in out:
        k = s["name"].strip().lower()
        if k not in low and k not in seen:
            seen.add(k)
            fresh.append(dict(s, name=s["name"].strip()))
    keep, dropped = families.keep(fresh)
    for name, why in dropped:
        log(f"  dropped subject {name}: {why}")
    return keep[:n]


def record_tried(subjects):
    """Mark subjects tried (and their roles used) in the queue repo right away, so a crash or restart never proposes
    them again. Returns the files to push."""
    import families
    tried = load(os.path.join(QUEUE, "tried.json"), [])
    save(os.path.join(QUEUE, "tried.json"), sorted(set(tried) | {s["name"] for s in subjects}), indent=0)
    return ["tried.json"] + (["roles.json"] if families.record_roles(subjects) else [])


def propose_api(prompt):
    import anthropic
    from judge_boards import MODEL
    r = anthropic.Anthropic().beta.messages.create(
        model=MODEL,
        max_tokens=6000,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    )
    return json.loads(next(b.text for b in r.content if b.type == "text"))["subjects"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--subjects", type=int, default=8)
    ap.add_argument("--seeds", type=int, default=CFG["seeds"])
    ap.add_argument("--dry-run", action="store_true", help="build and judge, but don't push to the queue")
    a = ap.parse_args()

    ensure_clone(QUEUE, CFG["queue_repo"])
    run = os.path.join(RUNS, a.date)
    spec = os.path.join(run, "subjects.json")
    if not os.path.exists(spec):
        subjects = propose(a.subjects, used_names())
        save(spec, {"date": a.date, "subjects": subjects}, indent=1)
        files = record_tried(subjects)
        if not a.dry_run:
            push(QUEUE, "main", f"Subjects for {a.date}", files)
    subjects = json.load(open(spec))["subjects"]
    log(f"{len(subjects)} subjects:", ", ".join(s["name"] for s in subjects))

    gen = os.path.join(run, "gen")
    subprocess.run([sys.executable, os.path.join(TOOLS, "gen_images.py"), spec, "--seeds", str(a.seeds),
                    "--out", gen], check=True)

    import pilot_boards as pb
    from gen_images import slug
    boards = pb.convert_all(subjects, gen)
    judge = pb.make_judge()
    picked = []
    for s in subjects:
        cands = []
        for path, rows, info in boards.get(s["name"], []):
            if not pb.usable(info):
                continue
            try:
                cands.append((judge.rate(s["name"], rows), path, rows, info))
            except Exception as e:  # noqa: BLE001
                log("judge error", s["name"], path, e)
        cands.sort(key=lambda c: (-c[0]["stars"], -c[3]["subject"]))
        good = [c for c in cands if c[0]["stars"] >= CFG.get("min_stars", 3)][:CFG["per_subject"]]
        log(f"  {s['name']:16s} {len(cands)} usable, judged {[c[0]['stars'] for c in cands]}, sending {len(good)}")
        for j, path, rows, info in good:
            seed = os.path.basename(path)[:-4]
            picked.append(dict(id=f"new-{a.date}-{slug(s['name'])}-{seed}", name=s["name"], rows=rows,
                               judge=j["stars"], reason=j["reason"], batch=a.date, thing=s["thing"]))
    save(os.path.join(run, "picked.json"), picked, indent=1)
    if a.dry_run:
        log(f"dry run: {len(picked)} boards would go to the queue")
        return

    ensure_clone(QUEUE, CFG["queue_repo"])
    qpath = os.path.join(QUEUE, "queue.json")
    queue = load(qpath, [])
    have = {b["id"] for b in queue}
    new = [b for b in picked if b["id"] not in have]
    save(qpath, queue + new, indent=0)
    push(QUEUE, "main", f"{len(new)} new boards for review ({a.date})", ["queue.json"])
    log(f"queued {len(new)} boards; {len(queue) + len(new)} waiting for review")


if __name__ == "__main__":
    main()
