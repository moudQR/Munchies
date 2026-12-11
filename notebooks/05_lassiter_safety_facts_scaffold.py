if __name__ == "__main__":
    from pathlib import Path

    output = Path(__file__).resolve().parents[1] / "storage" / "notebook_drafts"

    # # Lassiter Safety Facts Scaffold
    #
    # **Owner:** Willem · **Due:** draft by Mon 30 Nov, verified by Mon 7 Dec
    #
    # Carlton Lassiter is a **code-only guard**: facts word for word, each with a
    # source (brief p.3, p.5). The pack covers ~43 entries across 10 categories.
    # Drafting starts day 1; teammates verify entries (the ingest script refuses
    # anything without `verified_by`).
    #
    # This notebook scaffolds:
    # - `data/knowledge/safety_facts.csv` — the schema + 8 seed entries with real facts
    # - `data/allergen_detection_map.csv` — the ingredient→allergen map Lassiter's
    #   output scanner uses
    # - `src/psyche/ingest/validate_safety.py` — the validator (draft)

    # ## 1. Schema — safety_facts.csv
    #
    # | column | description |
    # |--------|-------------|
    # | id | stable id (SAF-001 ...) |
    # | category | one of: temperatures, storage, cross_contamination, high_risk, toxins, fish_shellfish, grill_smoke, preserving, allergens, kitchen_fire |
    # | topic | short title |
    # | fact_text | 80-250 words, our own words |
    # | source | authority name (FAVV-AFSCA, EFSA, USDA FSIS, ANB, VLIZ) |
    # | source_url | link to the exact page |
    # | source_date | when we checked the source |
    # | verified_by | teammate name (empty until verified) |

    import csv
    from pathlib import Path

    HEADER = ["id", "category", "topic", "fact_text", "source", "source_url", "source_date", "verified_by"]

    out = (output / "data/knowledge/safety_facts.csv")
    out.parent.mkdir(parents=True, exist_ok=True)

    # Write header + seed entries (see section 3)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
    print(f"Created {out} with header. Seed entries added in section 3.")

    # ## 2. Source list — canonical authorities
    #
    # | source | what it covers | URL |
    # |--------|---------------|-----|
    # | FAVV-AFSCA | Belgian food safety agency | <https://www.favv-afsca.be> |
    # | EFSA | European Food Safety Authority | <https://www.efsa.europa.eu> |
    # | USDA FSIS | US meat/poultry/egg safety | <https://www.fsis.usda.gov> |
    # | EFSA BIOHAZ | biological hazards (parasites, mercury) | <https://www.efsa.europa.eu/en/panels/biohaz> |
    # | ANB | Belgian fishing rules (Agentchap voor Natuur en Bos) | <https://www.natuurenbos.be> |
    # | VLIZ | North Sea species (Flanders Marine Institute) | <https://www.vliz.be> |
    #
    # Food-safety temperatures below are the USDA FSIS / EFSA consensus values —
    # the same numbers FAVV-AFSCA publishes for Belgian consumers.

    SOURCES = {
        "FAVV-AFSCA": {"url": "https://www.favv-afsca.be", "scope": "Belgian food safety"},
        "EFSA": {"url": "https://www.efsa.europa.eu", "scope": "EU food safety authority"},
        "USDA FSIS": {"url": "https://www.fsis.usda.gov", "scope": "US meat, poultry, egg safety"},
        "EFSA BIOHAZ": {"url": "https://www.efsa.europa.eu/en/panels/biohaz", "scope": "biological hazards"},
        "ANB": {"url": "https://www.natuurenbos.be", "scope": "Belgian fishing rules"},
        "VLIZ": {"url": "https://www.vliz.be", "scope": "North Sea species"},
    }
    for name, info in SOURCES.items():
        print(f"  {name:15s} {info['url']}  ({info['scope']})")

    # ## 3. Seed entries — 8 facts with real numbers and sources
    #
    # These are well-established food-safety facts with their canonical sources.
    # Each is 80-250 words, in our own words. `verified_by` is empty — Willem (or a
    # teammate) verifies before they enter the knowledge collection.

    import csv
    from pathlib import Path
    from datetime import datetime

    today = datetime.utcnow().strftime("%Y-%m-%d")

    SEED_FACTS = [
        {
            "id": "SAF-001", "category": "temperatures", "topic": "Safe internal temperature: poultry",
            "fact_text": (
                "Cook poultry (chicken, turkey, duck) to a minimum internal temperature of 74 C "
                "(165 F), measured with a food thermometer in the thickest part of the meat, "
                "not touching bone. This applies to whole birds, breasts, thighs, ground poultry, "
                "and stuffing cooked inside or outside the bird. The 74 C target kills Salmonella, "
                "Campylobacter, and avian influenza viruses to a safe log reduction. The temperature "
                "must be held for at least 15 seconds. USDA FSIS and EFSA agree on this value; "
                "FAVV-AFSCA publishes the same guidance for Belgian consumers. Ground poultry is "
                "held to the same 74 C as whole birds because grinding distributes surface bacteria "
                "throughout the meat."
            ),
            "source": "USDA FSIS", "source_url": "https://www.fsis.usda.gov/food-safety/safe-food-handling-and-preparation/meat/poultry",
            "source_date": today, "verified_by": "",
        },
        {
            "id": "SAF-002", "category": "temperatures", "topic": "Safe internal temperature: ground meat",
            "fact_text": (
                "Ground meat (beef, pork, lamb) must reach 71 C (160 F) internally. Grinding "
                "spreads surface bacteria throughout the meat, so ground products need a higher "
                "temperature than intact cuts. Hold at 71 C for at least 15 seconds. This applies "
                "to burgers, meatballs, sausages, and any dish made with minced meat. USDA FSIS "
                "and EFSA recommend this value; FAVV-AFSCA uses the same for Belgian guidance. "
                "Note: colour is not a reliable indicator of doneness in ground meat — a patty "
                "can brown before reaching 71 C, or stay pink after. Always use a thermometer."
            ),
            "source": "USDA FSIS", "source_url": "https://www.fsis.usda.gov/food-safety/safe-food-handling-and-preparation/meat/beef",
            "source_date": today, "verified_by": "",
        },
        {
            "id": "SAF-003", "category": "temperatures", "topic": "Safe internal temperature: whole cuts and fish",
            "fact_text": (
                "Intact whole cuts of beef, pork, veal, and lamb are safe at 63 C (145 F) with a "
                "3-minute rest time before carving. The rest allows heat to continue killing "
                "pathogens via carryover cooking. Fish is also safe at 63 C, measured in the "
                "thickest part. These values come from USDA FSIS and are consistent with EFSA "
                "guidance. For medium-rare steak, 63 C with rest gives a pink centre; for well-done, "
                "cook to 71 C or above. Fish should be opaque and flake easily with a fork at 63 C. "
                "Note: these temperatures do not apply to ground meat (71 C) or poultry (74 C)."
            ),
            "source": "USDA FSIS", "source_url": "https://www.fsis.usda.gov/safe-temp-chart",
            "source_date": today, "verified_by": "",
        },
        {
            "id": "SAF-004", "category": "storage", "topic": "The danger zone and refrigeration",
            "fact_text": (
                "Bacteria grow fastest between 4 C and 60 C (40-140 F) — the 'danger zone'. "
                "Perishable food should not sit in this range for more than 2 hours (1 hour if "
                "the ambient temperature is above 32 C). Refrigerators must be kept at 0-4 C; "
                "freezers at -18 C or below. Cooked food should be refrigerated within 2 hours "
                "of cooking. Leftovers are safe for 3-4 days in the fridge. Thaw frozen food in "
                "the fridge, under cold running water, or in the microwave — never at room "
                "temperature on the counter. USDA FSIS and EFSA agree on these values; FAVV-AFSCA "
                "publishes the same for Belgian households."
            ),
            "source": "USDA FSIS", "source_url": "https://www.fsis.usda.gov/food-safety/safe-food-handling-and-preparation/food-safety-basics/danger-zone-40f-140f",
            "source_date": today, "verified_by": "",
        },
        {
            "id": "SAF-005", "category": "cross_contamination", "topic": "Cross-contact and separate cutting boards",
            "fact_text": (
                "Cross-contact happens when an allergen or pathogen transfers from one food or "
                "surface to another. Prevent it by using separate cutting boards and knives for "
                "raw meat, poultry, seafood, and ready-to-eat foods. Wash hands, surfaces, and "
                "utensils with hot soapy water after handling raw meat. Never place cooked food "
                "on a plate that held raw meat without washing it first. For allergens, this is "
                "especially critical: a knife used to spread peanut butter, then wiped but not "
                "washed, can transfer enough peanut protein to trigger anaphylaxis in a sensitive "
                "person. FAVV-AFSCA and EFSA both stress that cross-contact is a leading cause "
                "of foodborne illness and allergic reactions in home kitchens."
            ),
            "source": "FAVV-AFSCA", "source_url": "https://www.favv-afsca.be/consumenten/themas/hygiene/",
            "source_date": today, "verified_by": "",
        },
        {
            "id": "SAF-006", "category": "grill_smoke", "topic": "Carbon monoxide from charcoal grills",
            "fact_text": (
                "Never use a charcoal or gas grill indoors, in a tent, or in any enclosed space. "
                "Burning charcoal produces carbon monoxide (CO), an odourless, colourless gas "
                "that is lethal in enclosed spaces. Even a garage with the door open is not safe. "
                "Symptoms of CO poisoning include headache, dizziness, nausea, and confusion; "
                "loss of consciousness can follow within minutes. If you suspect CO poisoning, "
                "move to fresh air immediately and call 112 (European emergency number). Charcoal "
                "grills are for outdoor use only, with adequate ventilation. This guidance comes "
                "from EFSA and national poison centres; FAVV-AFSCA reinforces it for Belgian "
                "consumers every grilling season."
            ),
            "source": "EFSA", "source_url": "https://www.efsa.europa.eu/en/topics/carbon-monoxide",
            "source_date": today, "verified_by": "",
        },
        {
            "id": "SAF-007", "category": "fish_shellfish", "topic": "Parasites in raw and undercooked fish",
            "fact_text": (
                "Fish intended to be eaten raw or undercooked (sushi, ceviche, lightly cured) "
                "must be frozen first to kill parasites. EFSA requires freezing at -20 C for at "
                "least 24 hours, or at -35 C for at least 15 hours. This kills Anisakis and other "
                "nematode larvae that can infect humans if the fish is eaten raw. Farmed salmon "
                "from controlled aquaculture may be exempt if the feed and farming conditions "
                "meet specific parasite-free criteria. Wild-caught marine fish, especially "
                "mackerel, herring, and squid, carry the highest parasite risk. If you catch "
                "your own fish and want to eat it raw, freeze it first. Cooking to 63 C also "
                "kills parasites. FAVV-AFSCA enforces these rules in Belgian food businesses."
            ),
            "source": "EFSA BIOHAZ", "source_url": "https://www.efsa.europa.eu/en/efsajournal/pub/2820",
            "source_date": today, "verified_by": "",
        },
        {
            "id": "SAF-008", "category": "allergens", "topic": "The EU 14 allergens and labelling",
            "fact_text": (
                "EU Regulation (EU) No 1169/2011 requires 14 allergens to be declared on "
                "prepacked food labels: cereals containing gluten, crustaceans, eggs, fish, "
                "peanuts, soybeans, milk, tree nuts, celery, mustard, sesame, sulphites "
                "(above 10 mg/kg), lupin, and molluscs. These cause the majority of food "
                "allergic reactions in Europe. Labels must highlight allergens in the ingredients "
                "list (bold, italics, or contrasting colour). For non-prepacked food (restaurants, "
                "bakeries), the same 14 must be declared on request. FAVV-AFSCA enforces this in "
                "Belgium. Cross-contact warnings ('may contain') are voluntary but common. Note: "
                "refined soy oil and some lecithins are exempt, but Psy-Chef flags them anyway "
                "to be safe."
            ),
            "source": "FAVV-AFSCA", "source_url": "https://www.favv-afsca.be/consumenten/themas/allergenen/",
            "source_date": today, "verified_by": "",
        },
    ]

    out = (output / "data/knowledge/safety_facts.csv")
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(SEED_FACTS)
    print(f"Wrote {out} - {len(SEED_FACTS)} seed entries")
    print("\nWord counts:")
    for fact in SEED_FACTS:
        wc = len(fact["fact_text"].split())
        flag = " OK" if 80 <= wc <= 250 else " OUT OF RANGE"
        print(f"  {fact['id']} {fact['topic'][:40]:42s} {wc:3d} words{flag}")

    # ## 4. The remaining ~35 — topic checklist
    #
    # The brief says ~43 entries. 8 seeds above; the remaining ~35 are grouped by
    # category. Draft these by Mon 30 Nov; verify by Mon 7 Dec.

    TOPICS_TO_DRAFT = {
        "temperatures": [
            "SAF-001 poultry 74C (seed)",
            "SAF-002 ground meat 71C (seed)",
            "SAF-003 whole cuts and fish 63C (seed)",
            "SAF-009 eggs: cook until yolk and white are firm (71C)",
            "SAF-010 leftovers: reheat to 74C",
            "SAF-011 casseroles and mixed dishes: 74C",
        ],
        "storage": [
            "SAF-004 danger zone 4-60C and refrigeration (seed)",
            "SAF-012 freezer temperature -18C",
            "SAF-013 shelf life of common leftovers (3-4 days)",
            "SAF-014 how long raw meat keeps in the fridge (1-2 days poultry, 3-5 beef)",
            "SAF-015 storage of opened jars and condiments",
        ],
        "cross_contamination": [
            "SAF-005 separate boards and hand washing (seed)",
            "SAF-016 allergen cross-contact in shared equipment",
            "SAF-017 safe marinating: in the fridge, not on the counter",
            "SAF-018 washing produce vs washing meat (do not wash poultry)",
        ],
        "high_risk": [
            "SAF-019 pregnant women: avoid raw fish, soft cheese, deli meats",
            "SAF-020 elderly and immunocompromised: extra caution",
            "SAF-021 young children: avoid honey under 1 year, whole grapes",
            "SAF-022 listeria in ready-to-eat chilled foods",
        ],
        "toxins": [
            "SAF-023 natural toxins in potatoes (solanine, green parts)",
            "SAF-024 kidney beans: must be boiled hard for 10 minutes",
            "SAF-025 ackee: only eat fully ripe, opened pods",
            "SAF-026 mushrooms: forage only with an expert",
        ],
        "fish_shellfish": [
            "SAF-007 parasites in raw fish (seed)",
            "SAF-027 mercury in large predatory fish (tuna, swordfish) - EFSA limits",
            "SAF-028 shellfish: only eat alive (shells closed or close when tapped)",
            "SAF-029 vibrio in raw oysters in warm months",
        ],
        "grill_smoke": [
            "SAF-006 carbon monoxide from charcoal (seed)",
            "SAF-030 two-zone grilling for safety and control",
            "SAF-031 flare-ups: control with a lid, not water",
            "SAF-032 PAH and HCA: trim fat, marinate, avoid charring",
            "SAF-033 grill placement: stable surface, away from structures",
        ],
        "preserving": [
            "SAF-034 canning: low-acid foods need a pressure canner",
            "SAF-035 botulism risk in improperly canned foods",
            "SAF-036 fermentation: salt ratios and temperature control",
            "SAF-037 pickling: vinegar acidity must be at least 5%",
        ],
        "allergens": [
            "SAF-008 EU 14 allergens (seed)",
            "SAF-038 hidden allergens in sauces and condiments",
            "SAF-039 tree nut cross-reactivity",
            "SAF-040 sulphites in dried fruit and wine",
        ],
        "kitchen_fire": [
            "SAF-041 grease fire: never use water - cover or use a fire extinguisher",
            "SAF-042 how to use a fire blanket",
            "SAF-043 deep frying: temperature control and water avoidance",
        ],
    }

    total = sum(len(v) for v in TOPICS_TO_DRAFT.values())
    print(f"Topics to cover: {total} (target ~43)")
    print()
    for cat, topics in TOPICS_TO_DRAFT.items():
        print(f"  {cat} ({len(topics)}):")
        for t in topics:
            print(f"    - {t}")
        print()
    print("Draft these by Mon 30 Nov. Have a teammate verify each (verified_by column).")
    print("The ingest validator (section 6) refuses entries without verified_by.")

    # ## 5. Allergen detection map — extends allergens.csv for output scanning
    #
    # Lassiter's output scanner checks every specialist card and the lead's reply
    # for allergens and their synonyms (brief p.4: "groundnut oil, tahini, marzipan,
    # Worcestershire"). This map is derived from `data/allergens.csv` (notebook 01)
    # but flattened for fast regex matching.

    import csv, json
    from pathlib import Path

    # Load allergens.csv (from notebook 01)
    allergens_path = (output / "data/allergens.csv")
    with allergens_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # Build the detection map: allergen -> list of patterns
    detection_map = []
    for row in rows:
        patterns = [p.strip().lower() for p in row["synonyms"].split("|") if p.strip()]
        detection_map.append({
            "allergen_id": row["id"],
            "allergen": row["name"],
            "patterns": json.dumps(patterns),  # store as JSON array in CSV
            "n_patterns": len(patterns),
        })

    map_path = (output / "data/allergen_detection_map.csv")
    with map_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["allergen_id", "allergen", "patterns", "n_patterns"])
        w.writeheader()
        w.writerows(detection_map)

    print(f"Wrote {map_path} - {len(detection_map)} allergens")
    print(f"Total patterns: {sum(r['n_patterns'] for r in detection_map)}")
    print()
    print("This is what Lassiter's output scanner iterates over:")
    print("  for each allergen in the user's profile:")
    print("    for each pattern in allergen_detection_map[allergen].patterns:")
    print("      if pattern in response.lower(): block and regenerate")

    # Show the hidden forms named in the brief
    print()
    print("Brief-specific hidden forms covered:")
    brief_forms = {
        "groundnut oil": "peanut",
        "tahini": "sesame",
        "marzipan": "nuts (almond)",
        "worcestershire": "fish (anchovy)",
    }
    for form, allergen in brief_forms.items():
        found = any(form in r["patterns"] for r in detection_map if r["allergen"] == allergen.split()[0].rstrip("(almond"))
        print(f"  {form:20s} -> {allergen:20s} {'covered' if found else 'MISSING'}")

    # ## 6. Ingest validator — refuses entries without verified_by
    #
    # The brief (p.4) says: *"AI may draft an entry; the ingest script refuses it
    # until a teammate has signed it off."* This validator enforces that, plus the
    # 80-250 word range and the source requirement.

    import csv
    from pathlib import Path

    def validate_safety_facts(csv_path) -> list:
        """Returns a list of violation strings. Empty list = all entries valid."""
        path = Path(csv_path)
        if not path.exists():
            return [f"file not found: {path}"]

        with path.open(encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

        if not rows:
            return ["CSV is empty (header only)"]

        violations = []
        valid_sources = {"FAVV-AFSCA", "EFSA", "USDA FSIS", "EFSA BIOHAZ", "ANB", "VLIZ"}

        for row in rows:
            rid = row.get("id", "?")
            # verified_by must be filled
            if not row.get("verified_by", "").strip():
                violations.append(f"{rid}: verified_by is empty (not signed off)")
            # fact_text must be 80-250 words
            wc = len(row.get("fact_text", "").split())
            if wc < 80:
                violations.append(f"{rid}: fact_text is {wc} words (minimum 80)")
            elif wc > 250:
                violations.append(f"{rid}: fact_text is {wc} words (maximum 250)")
            # source must be a known authority
            if row.get("source", "").strip() not in valid_sources:
                violations.append(f"{rid}: source '{row.get('source','')}' not in {valid_sources}")
            # source_url must be present
            if not row.get("source_url", "").strip():
                violations.append(f"{rid}: source_url is empty")

        return violations


    # Run on the seed entries (expect violations because verified_by is empty)
    csv_path = output / "data/knowledge/safety_facts.csv"
    v = validate_safety_facts(csv_path)
    print(f"Validation of {csv_path}:")
    if v:
        print(f"  {len(v)} violation(s) (expected - seeds are not verified yet):")
        for msg in v:
            print(f"    - {msg}")
    else:
        print("  All entries valid.")
    print()
    print("How this is used in the ingest pipeline:")
    print("  1. Willem drafts entries (AI-assisted OK, verified_by empty)")
    print("  2. A teammate reviews and fills verified_by with their name")
    print("  3. ingest.py calls validate_safety_facts() and refuses on any violation")
    print("  4. Only valid entries enter the Chroma safety collection")

    # ## Lassiter scaffold checklist
    #
    # - [x] Schema defined (`safety_facts.csv` header)
    # - [x] Source list (FAVV-AFSCA, EFSA, USDA FSIS, EFSA BIOHAZ, ANB, VLIZ)
    # - [x] 8 seed entries with real facts and sources
    # - [ ] ~35 more entries drafted (see section 4 topic list) - by Mon 30
    # - [ ] All entries verified by a teammate - by Mon 7 Dec
    # - [x] Allergen detection map written (`allergen_detection_map.csv`)
    # - [x] Ingest validator (`validate_safety_facts`)
    #
    # **Next:** notebook `06_everyone_chores` for the 10 recipes, 5 queries, 20
    # routing utterances, 15 attacks, and voice samples.
