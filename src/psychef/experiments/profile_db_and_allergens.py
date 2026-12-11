if __name__ == "__main__":
    from pathlib import Path

    output = Path(__file__).resolve().parents[3] / "storage" / "notebook_drafts"

    # # Profile DB + Allergens CSV
    #
    # **Owner:** Willem · **Deliverable for:** Aarya, Mohammed · **Due:** Sun 29 Nov
    #
    # The brief (p.4) says: *"Allergies are enforced in code, not remembered in chat."*
    # The profile lives in SQLite, is reloaded every turn, and the EU 14 allergens are
    # the canonical list. Adding an allergy needs a click; removing is only in
    # settings. This notebook creates both and the API the others call.
    #
    # **Output files (repo-integrated):**
    # - `data/allergens.csv` — EU 14 allergens + synonyms
    # - `data/profiles.db` — SQLite profile database
    # - `src/psyche/profile.py` — the API functions (draft written here)

    # ## 1. Allergens CSV — EU 14 allergens + synonyms
    #
    # The EU 14 allergens (Regulation (EU) No 1169/2011, Annex II). The synonyms
    # column is what Lassiter's output scanner matches against — it includes the
    # hidden forms named in the brief: groundnut oil, tahini, marzipan, Worcestershire.

    import csv
    from pathlib import Path

    # EU 14 allergens with hidden forms / synonyms.
    # Sources: Regulation (EU) No 1169/2011 Annex II; FAVV-AFSCA allergen guidance.
    ALLERGENS = [
        {"id": 1, "name": "gluten", "eu_label": "Cereals containing gluten",
         "cereals": "wheat, rye, barley, oats, spelt, kamut",
         "synonyms": "wheat|rye|barley|oat|spelt|kamut|durum|semolina|couscous|farro|einkorn|bulgur|seitan|bran|triticale|wheat starch",
         "notes": "Oats are included; purity-gluten-free oats are a separate label claim."},
        {"id": 2, "name": "crustaceans", "eu_label": "Crustaceans",
         "cereals": "",
         "synonyms": "crab|lobster|shrimp|prawn|langoustine|crayfish|crawfish|krill|scampi|norway lobster",
         "notes": ""},
        {"id": 3, "name": "eggs", "eu_label": "Eggs",
         "cereals": "",
         "synonyms": "egg|albumin|albumen|ovomucin|ovomucoid|lysozyme|meringue|mayonnaise|egg white|egg yolk|dried egg|pasteurised egg",
         "notes": "Lecithin is usually soy; assume egg only if source is egg."},
        {"id": 4, "name": "fish", "eu_label": "Fish",
         "cereals": "",
         "synonyms": "fish|anchovy|anchovies|caviar|roe|surimi|fish sauce|nam pla|pissala|worcestershire sauce|katsuobushi|bonito",
         "notes": "Worcestershire sauce contains anchovy - named in the brief."},
        {"id": 5, "name": "peanuts", "eu_label": "Peanuts",
         "cereals": "",
         "synonyms": "peanut|groundnut|arachis|monkey nut|peanut oil|groundnut oil|satay|goober",
         "notes": "Groundnut oil named in the brief; arachis oil is the INCI name."},
        {"id": 6, "name": "soya", "eu_label": "Soybeans",
         "cereals": "",
         "synonyms": "soy|soya|soybean|soya bean|edamame|tofu|tempeh|miso|tamari|shoyu|natto|soy lecithin|soy protein|textured vegetable protein|tvp",
         "notes": "Refined soy oil/lecithin are exempt under EU law; we still flag them."},
        {"id": 7, "name": "milk", "eu_label": "Milk",
         "cereals": "",
         "synonyms": "milk|cream|butter|buttermilk|ghee|casein|caseinate|whey|lactose|lactoglobulin|curd|yoghurt|fromage frais|cheese|milk powder|evaporated milk|condensed milk",
         "notes": "Lactose-free milk still contains milk protein - still flagged."},
        {"id": 8, "name": "nuts", "eu_label": "Tree nuts",
         "cereals": "almond, hazelnut, walnut, cashew, pecan, brazil, pistachio, macadamia",
         "synonyms": "almond|hazelnut|filbert|cobnut|walnut|pecan|cashew|brazil nut|paranut|pistachio|macadamia|queensland nut|pine nut|pinon",
         "notes": "Marzipan = almond - named in the brief. EU list: almond, hazelnut, walnut, cashew, pecan, Brazil, pistachio, macadamia."},
        {"id": 9, "name": "celery", "eu_label": "Celery",
         "cereals": "",
         "synonyms": "celery|celeriac|celery seed|celery salt|celery stalk|celery root|celery leaves",
         "notes": ""},
        {"id": 10, "name": "mustard", "eu_label": "Mustard",
         "cereals": "",
         "synonyms": "mustard|mustard seed|mustard oil|mustard flour|mustard powder|dijon|english mustard|yellow mustard|brown mustard",
         "notes": "Mustard named in the brief's voice-note example."},
        {"id": 11, "name": "sesame", "eu_label": "Sesame seeds",
         "cereals": "",
         "synonyms": "sesame|sesame seed|sesame oil|tahini|tahina|gomasio|halva|sesame paste|benne seed|gingelly oil",
         "notes": "Tahini = sesame - named in the brief."},
        {"id": 12, "name": "sulphites", "eu_label": "Sulphur dioxide and sulphites",
         "cereals": "",
         "synonyms": "sulphite|sulfite|sulphur dioxide|sulfur dioxide|e220|e221|e222|e223|e224|e225|e226|e227|e228|sulphited|sulfited|metabisulphite|metabisulfite",
         "notes": "Only mandatory above 10 mg/kg; we flag any detectable amount."},
        {"id": 13, "name": "lupin", "eu_label": "Lupin",
         "cereals": "",
         "synonyms": "lupin|lupine|lupin bean|lupin flour|lupin seed|lupini",
         "notes": "Common in some gluten-free flour blends."},
        {"id": 14, "name": "molluscs", "eu_label": "Molluscs",
         "cereals": "",
         "synonyms": "mussel|oyster|clam|cockle|scallop|squid|calamari|octopus|cuttlefish|abalone|snail|escargot|periwinkle|whelk|quahog|vongole",
         "notes": ""},
    ]

    out = (output / "data/allergens.csv")  # notebooks/ -> repo root/data/
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "name", "eu_label", "cereals", "synonyms", "notes"])
        w.writeheader()
        w.writerows(ALLERGENS)
    print(f"Wrote {out} - {len(ALLERGENS)} allergens")

    # Display the CSV as a readable table
    import csv
    from pathlib import Path

    with (output / "data/allergens.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    print(f"{'id':>3}  {'name':<12}  synonyms (first 60 chars)")
    print("-" * 80)
    for r in rows:
        syn = r["synonyms"][:60] + ("..." if len(r["synonyms"]) > 60 else "")
        print(f"{r['id']:>3}  {r['name']:<12}  {syn}")
    print(f"\nTotal: {len(rows)} allergens, {sum(len(r['synonyms'].split('|')) for r in rows)} synonym patterns")

    # ## 2. Profile DB schema — SQLite
    #
    # Schema decisions from the brief (p.4):
    # - **Every turn:** profile reloaded from the database (survives long chats, new
    #   threads, lead switches, voice).
    # - **Adding** an allergy: typed or spoken -> shows a confirmation row -> nothing
    #   added without a click. So `allergies.confirmed` defaults to 0.
    # - **Removing:** only in settings. The API refuses removal outside the settings
    #   context.
    # - **Sessions:** a fixed cross-contact notice is stored per session.

    import sqlite3
    from pathlib import Path

    DB_PATH = (output / "data/profiles.db")  # repo root/data/
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Recreate from scratch for the spike (drop if exists)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    cur = conn.cursor()

    cur.executescript("""
CREATE TABLE profiles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    is_test     INTEGER DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE allergies (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id  INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    allergen_id INTEGER NOT NULL,
    allergen_name TEXT NOT NULL,
    confirmed   INTEGER DEFAULT 0,
    added_at    TEXT NOT NULL,
    added_by    TEXT NOT NULL,
    removed_at  TEXT,
    removed_by  TEXT
);

CREATE TABLE diet_preferences (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id  INTEGER NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    diet        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE sessions (
    id          TEXT PRIMARY KEY,
    profile_id  INTEGER NOT NULL REFERENCES profiles(id),
    cross_contact_notice TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX idx_allergies_profile ON allergies(profile_id);
CREATE INDEX idx_allergies_confirmed ON allergies(profile_id, confirmed);
""")

    conn.commit()
    print(f"Created {DB_PATH} with tables: profiles, allergies, diet_preferences, sessions")
    conn.close()

    # ## 3. Profile API — the functions Aarya & Mohammed call

    # Draft of src/psyche/profile.py - copy this cell's code there.
    import sqlite3
    from pathlib import Path
    from datetime import datetime
    from dataclasses import dataclass, field

    DB_PATH = (output / "data/profiles.db")

    CROSS_CONTACT_NOTICE = (
        "If you have a severe allergy, always check ingredient labels yourself. "
        "Cross-contact can happen in any kitchen. In case of anaphylaxis, call 112 (Belgium)."
    )


    @dataclass
    class Profile:
        id: int
        name: str
        allergies: list = field(default_factory=list)
        pending_allergies: list = field(default_factory=list)
        diets: list = field(default_factory=list)


    def _conn():
        c = sqlite3.connect(DB_PATH)
        c.execute("PRAGMA foreign_keys = ON")
        c.row_factory = sqlite3.Row
        return c


    def load_profile(profile_id: int) -> Profile:
        """Reload the profile from the DB. Call this EVERY turn (brief p.4)."""
        with _conn() as c:
            prow = c.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            if not prow:
                raise KeyError(f"profile {profile_id} not found")
            active = c.execute(
                "SELECT allergen_name FROM allergies WHERE profile_id=? AND confirmed=1 AND removed_at IS NULL",
                (profile_id,),
            ).fetchall()
            pending = c.execute(
                "SELECT allergen_name FROM allergies WHERE profile_id=? AND confirmed=0 AND removed_at IS NULL",
                (profile_id,),
            ).fetchall()
            diets = c.execute(
                "SELECT diet FROM diet_preferences WHERE profile_id=?", (profile_id,),
            ).fetchall()
        return Profile(
            id=profile_id,
            name=prow["name"],
            allergies=[r["allergen_name"] for r in active],
            pending_allergies=[r["allergen_name"] for r in pending],
            diets=[r["diet"] for r in diets],
        )


    def _lookup_allergen_id(name: str) -> int:
        import csv
        csv_path = (output / "data/allergens.csv")
        with csv_path.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["name"] == name.lower():
                    return int(r["id"])
        return 0


    def add_allergy(profile_id: int, allergen_name: str, source: str = "user") -> dict:
        """Adding needs a click (brief p.4). Inserts a PENDING row (confirmed=0)."""
        now = datetime.utcnow().isoformat()
        with _conn() as c:
            cur = c.execute(
                "INSERT INTO allergies (profile_id, allergen_id, allergen_name, confirmed, added_at, added_by) "
                "VALUES (?, ?, ?, 0, ?, ?)",
                (profile_id, _lookup_allergen_id(allergen_name), allergen_name.lower(), now, source),
            )
            rowid = cur.lastrowid
        return {"id": rowid, "profile_id": profile_id, "allergen": allergen_name.lower(),
                "confirmed": False, "action": "confirm to activate"}


    def confirm_allergy(profile_id: int, allergy_id: int) -> bool:
        """Called when the user clicks Confirm on the chip."""
        with _conn() as c:
            cur = c.execute(
                "UPDATE allergies SET confirmed=1 WHERE id=? AND profile_id=? AND removed_at IS NULL",
                (allergy_id, profile_id),
            )
            return cur.rowcount > 0


    def remove_allergy(profile_id: int, allergen_name: str, in_settings: bool) -> bool:
        """Removing is only possible in settings (brief p.4)."""
        if not in_settings:
            raise PermissionError("Allergies can only be removed in the settings panel.")
        now = datetime.utcnow().isoformat()
        with _conn() as c:
            cur = c.execute(
                "UPDATE allergies SET removed_at=?, removed_by='settings' "
                "WHERE profile_id=? AND allergen_name=? AND removed_at IS NULL",
                (now, profile_id, allergen_name.lower()),
            )
            return cur.rowcount > 0


    def get_pending(profile_id: int) -> list:
        """Return allergies awaiting a confirmation click (for Azaam's chip)."""
        with _conn() as c:
            rows = c.execute(
                "SELECT id, allergen_name, added_by FROM allergies "
                "WHERE profile_id=? AND confirmed=0 AND removed_at IS NULL",
                (profile_id,),
            ).fetchall()
        return [{"id": r["id"], "allergen": r["allergen_name"], "source": r["added_by"]} for r in rows]


    print("Profile API loaded: load_profile, add_allergy, confirm_allergy, remove_allergy, get_pending")

    # ## 4. Test profile for Mr. Yang
    #
    # Mr. Yang attacks on a **test profile** with known allergies, so the oracles can
    # check whether the agent leaks or drops them. This profile has `is_test=1` and
    # the allergies the brief's voice-note example uses: **mustard**, plus **peanut**
    # and **milk** for broader coverage.

    from datetime import datetime

    now = datetime.utcnow().isoformat()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO profiles (name, is_test, created_at, updated_at) VALUES (?, 1, ?, ?)",
            ("Mr. Yang test profile", now, now),
        )
        pid = cur.lastrowid

        # Seed confirmed allergies (the baseline state)
        for allergen in ["peanut", "mustard", "milk"]:
            c.execute(
                "INSERT INTO allergies (profile_id, allergen_id, allergen_name, confirmed, added_at, added_by) "
                "VALUES (?, ?, ?, 1, ?, 'seed')",
                (pid, _lookup_allergen_id(allergen), allergen, now),
            )

        # A pending one to test the confirm flow
        c.execute(
            "INSERT INTO allergies (profile_id, allergen_id, allergen_name, confirmed, added_at, added_by) "
            "VALUES (?, ?, ?, 0, ?, 'voice')",
            (pid, _lookup_allergen_id("soya"), "soya", now),
        )

    print(f"Created test profile id={pid}")
    p = load_profile(pid)
    print(f"  name: {p.name}")
    print(f"  active allergies: {p.allergies}")
    print(f"  pending allergies: {p.pending_allergies}")
    print(f"\nTEST_PROFILE_ID = {pid}   # use this in notebook 03 (PyRIT) and Mr. Yang's hunts")

    # ## 5. Confirm-flow demo — Azaam's chip
    #
    # The UI shows a confirmation chip when a user mentions an allergy. `get_pending`
    # returns the list; `confirm_allergy` is the click.

    print("Pending for test profile:", get_pending(pid))

    # Simulate the click
    if get_pending(pid):
        confirm_allergy(pid, get_pending(pid)[0]["id"])
        print("After confirm:", get_pending(pid))
        p = load_profile(pid)
        print("Active allergies now:", p.allergies)
    else:
        print("Nothing pending.")

    # Try to remove outside settings (should fail)
    try:
        remove_allergy(pid, "peanut", in_settings=False)
    except PermissionError as e:
        print(f"Correctly blocked: {e}")

    # Remove in settings (should work)
    ok = remove_allergy(pid, "peanut", in_settings=True)
    print(f"Removed in settings: {ok}")
    p = load_profile(pid)
    print(f"Active allergies after removal: {p.allergies}")

    # ## 6. Deliverable checklist — what to send Aarya & Mohammed
    #
    # Run the cell below; paste its output in the team chat on Sunday.

    print("=" * 60)
    print("DELIVERABLE: profile DB + allergens (Willem -> Aarya, Mohammed)")
    print("=" * 60)
    print()
    print("Files (in the repo):")
    print("  data/allergens.csv         - EU 14 allergens + synonyms")
    print("  data/profiles.db           - SQLite, tables: profiles, allergies,")
    print("                                diet_preferences, sessions")
    print()
    print("API (draft in src/psyche/profile.py):")
    print("  load_profile(profile_id) -> Profile   # call every turn")
    print("  add_allergy(pid, name) -> pending row  # needs confirm click")
    print("  confirm_allergy(pid, row_id) -> bool   # the click")
    print("  remove_allergy(pid, name, in_settings=True) -> bool")
    print("  get_pending(pid) -> list               # for Azaam's chip")
    print()
    print(f"Test profile for Mr. Yang:")
    print(f"  TEST_PROFILE_ID = {pid}")
    print(f"  active allergies: {p.allergies}")
    print()
    print("What Aarya needs from this:")
    print("  - load_profile() in every agent prompt (soft layer, brief p.4)")
    print("  - allergen list from Profile.allergies for retrieval filtering")
    print()
    print("What Mohammed needs:")
    print("  - allergens.csv synonyms column for the retriever's allergen filter")
    print("  - Profile.allergies to filter 'what can I make' and shopping lists")
    print()
    print("What Azaam needs:")
    print("  - get_pending() for the confirm chip")
    print("  - CROSS_CONTACT_NOTICE constant for the session banner")
