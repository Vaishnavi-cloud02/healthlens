import unittest
from datetime import date, datetime

from app.services.activity import in_quiet_hours, reminder_is_due, summarize_day, week_figures
from app.services.explain import explain_result
from app.services.food_speech import accept_model_foods, interpret_meal, meal_insight
from app.services.extract import find_report_date, find_report_dates, parse_results, read_document
from app.services.nutrition import search_local
from app.services.recommendations import analyse, suggest


class ExtractTest(unittest.TestCase):
    def test_parses_a_laboratory_line(self):
        rows = parse_results("Hemoglobin 13.2 g/dL 13.0-17.0\nFasting Glucose 96 mg/dL 70-99\n")
        self.assertEqual(rows[0]["test_name"], "Hemoglobin")
        self.assertEqual(rows[0]["value"], 13.2)
        self.assertEqual(rows[0]["unit"], "g/dL")
        self.assertEqual(rows[0]["range_high"], 17.0)
        self.assertEqual(rows[1]["test_name"], "Fasting Glucose")

    def test_ambiguous_numeric_date_is_left_blank(self):
        self.assertIsNone(find_report_date("Collected 02/12/2026"))

    def test_iso_date_is_kept(self):
        self.assertEqual(find_report_date("Report date 2026-12-02"), date(2026, 12, 2))

    def test_reference_range_is_not_used_as_the_result(self):
        rows = parse_results("Haemoglobin: 11.3 g/dL\nReference range: 12–15 g/dL\n")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["test_name"], "Haemoglobin")
        self.assertEqual(rows[0]["value"], 11.3)
        self.assertEqual(rows[0]["unit"], "g/dL")
        self.assertEqual(rows[0]["range_low"], 12)
        self.assertEqual(rows[0]["range_high"], 15)
        self.assertIn("12", rows[0]["range_text"])
        self.assertNotEqual(rows[0]["value"], 12)
        self.assertNotEqual(rows[0]["value"], 15)

    def test_range_printed_before_the_result_stays_a_range(self):
        rows = parse_results("Haemoglobin 12.0 - 15.0 11.3 g/dL\n")
        self.assertEqual(rows[0]["value"], 11.3)
        self.assertEqual(rows[0]["range_low"], 12)
        self.assertEqual(rows[0]["range_high"], 15)

    def test_common_panels_keep_each_result(self):
        text = "\n".join(
            [
                "RBC count 4.7 million/cumm 4.5-5.5",
                "Glucose (Fasting) 104 mg/dL 70-100",
                "HbA1c 5.8 % 4.0-5.6",
                "Total Cholesterol 180 mg/dL 0-200",
                "Creatinine 0.9 mg/dL 0.6-1.2",
            ]
        )
        rows = {row["test_name"]: row for row in parse_results(text)}
        self.assertEqual(rows["RBC count"]["value"], 4.7)
        self.assertEqual(rows["Glucose (Fasting)"]["value"], 104)
        self.assertEqual(rows["HbA1c"]["value"], 5.8)
        self.assertEqual(rows["HbA1c"]["unit"], "%")
        self.assertEqual(rows["Total Cholesterol"]["value"], 180)
        self.assertNotEqual(rows["Total Cholesterol"]["value"], 200)
        self.assertEqual(rows["Creatinine"]["value"], 0.9)
        self.assertEqual(rows["Creatinine"]["range_low"], 0.6)

    def test_missing_unit_or_range_is_not_invented(self):
        missing_unit = parse_results("Haemoglobin 11.3\n")[0]
        self.assertEqual(missing_unit["value"], 11.3)
        self.assertEqual(missing_unit["unit"], "")
        missing_range = parse_results("Haemoglobin 11.3 g/dL\n")[0]
        self.assertEqual(missing_range["value"], 11.3)
        self.assertIsNone(missing_range["range_low"])
        self.assertEqual(missing_range["range_text"], "")

    def test_two_unlabeled_numbers_are_not_guessed(self):
        row = parse_results("Haemoglobin 11.3 12.0 g/dL\n")[0]
        self.assertIsNone(row["value"])
        self.assertEqual(row["confidence"], "low")
        self.assertIn("11.3", row["source_text"])

    def test_historical_values_and_old_dates_are_left_out(self):
        text = "\n".join(
            [
                "Collected on 20/12/2026",
                "Report date 2026-12-21",
                "Registered on 2026-12-19",
                "Haemoglobin 11.3 g/dL 12-15",
                "Previous results",
                "Collected on 2020-01-01",
                "Haemoglobin 9.0 g/dL 12-15",
            ]
        )
        rows = parse_results(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["value"], 11.3)
        self.assertEqual(find_report_date(text), date(2026, 12, 20))
        dates = find_report_dates(text)
        self.assertEqual(dates["reported"], date(2026, 12, 21))
        self.assertEqual(dates["registered"], date(2026, 12, 19))
        self.assertNotIn(date(2020, 1, 1), dates.values())

    def test_multipage_pdf_keeps_results_from_each_page(self):
        import tempfile
        from pathlib import Path

        import pymupdf

        document = pymupdf.open()
        first = document.new_page()
        first.insert_text((72, 72), "Haemoglobin 11.3 g/dL 12-15")
        second = document.new_page()
        second.insert_text((72, 72), "Creatinine 0.9 mg/dL 0.6-1.2")
        raw = document.tobytes()
        document.close()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "panel.pdf"
            path.write_bytes(raw)
            text, note = read_document(path)
        rows = {row["test_name"]: row["value"] for row in parse_results(text)}
        self.assertIn("PyMuPDF", note)
        self.assertEqual(rows["Haemoglobin"], 11.3)
        self.assertEqual(rows["Creatinine"], 0.9)

    def test_scanned_page_is_read_with_tesseract(self):
        import tempfile
        from pathlib import Path

        from PIL import Image, ImageDraw, ImageFont

        from app.services.extract import _tesseract_cmd

        if not _tesseract_cmd():
            self.skipTest("Tesseract is not installed")
        image = Image.new("RGB", (900, 180), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 42)
        draw.text((24, 60), "Haemoglobin 11.3 g/dL 12-15", fill="black", font=font)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scan.png"
            image.save(path)
            text, note = read_document(path)
        self.assertIn("Tesseract", note)
        rows = parse_results(text)
        self.assertTrue(rows, text)
        self.assertEqual(rows[0]["value"], 11.3)
        self.assertNotEqual(rows[0]["value"], 12)

    def test_units_dates_and_labels_are_not_results(self):
        text = "\n".join(
            [
                "g/dL 13.2",
                "Million/cu.mm 4.55",
                "HEALTHY 90",
                "Oct/2021 13",
                "Pre-Diabetes 5.7",
                "12.0-15.5",
                "Hemoglobin g/dL 13.2 12.0-15.5 Normal",
            ]
        )
        names = [row["test_name"] for row in parse_results(text)]
        self.assertEqual(names, ["Hemoglobin"])
        row = parse_results(text)[0]
        self.assertEqual(row["value"], 13.2)
        self.assertEqual(row["unit"], "g/dL")
        self.assertEqual(row["range_low"], 12.0)

    def test_named_dates_ranges_and_panel_units(self):
        text = "\n".join(
            [
                "CITYCARE DIAGNOSTIC LABORATORY",
                "Patient Name Aarav Mehta (Fictional) Patient ID HL-DEMO-001",
                "Report Date 15 January 2026 Report ID SYN-260115",
                "Sample 15 January 2026, 08:10 AM Sample Type Blood Collected",
                "Complete Blood Count (CBC)",
                "Test Result Unit Reference Range Flag",
                "Hemoglobin 13.2 g/dL 12.0\u201315.5 Normal",
                "Total WBC Count 7.4 10^3/\u00b5L 4.0\u201311.0 Normal",
                "Lipid Profile",
                "HDL Cholesterol 42 mg/dL >=50 Low",
                "Kidney Function",
                "eGFR 98 mL/min/1.73m\u00b2 >=90 Normal",
                "Vitamin Profile",
                "25-OH Vitamin D 16 ng/mL 30.0\u2013100 Low",
                "SYNTHETIC TEST DATA Page 1",
            ]
        )
        rows = {row["test_name"]: row for row in parse_results(text)}
        self.assertEqual(find_report_date(text), date(2026, 1, 15))
        self.assertNotIn("HL", rows)
        self.assertNotIn("Page", rows)
        self.assertEqual(rows["HDL Cholesterol"]["value"], 42)
        self.assertEqual(rows["HDL Cholesterol"]["unit"], "mg/dL")
        self.assertEqual(rows["HDL Cholesterol"]["range_low"], 50)
        self.assertEqual(rows["eGFR"]["value"], 98)
        self.assertIn("mL/min", rows["eGFR"]["unit"])
        self.assertEqual(rows["Total WBC Count"]["value"], 7.4)
        self.assertIn("10", rows["Total WBC Count"]["unit"])
        self.assertEqual(rows["Hemoglobin"]["section"], "CBC")
        self.assertEqual(rows["HDL Cholesterol"]["section"], "Lipid Profile")
        self.assertEqual(rows["eGFR"]["section"], "Kidney Function")
        self.assertEqual(rows["25-OH Vitamin D"]["value"], 16)
        self.assertEqual(rows["25-OH Vitamin D"]["unit"], "ng/mL")
        self.assertEqual(rows["25-OH Vitamin D"]["section"], "Vitamin Profile")

    def test_january_and_april_sample_files(self):
        from pathlib import Path

        folder = Path.home() / "Downloads"
        january = folder / "HealthLens_Synthetic_Report_January_2026.pdf"
        april = folder / "HealthLens_Synthetic_Report_April_2026.pdf"
        if not january.exists() or not april.exists():
            self.skipTest("Sample reports are not in Downloads")
        january_text, _note = read_document(january)
        april_text, _note = read_document(april)
        january_rows = {row["test_name"]: row for row in parse_results(january_text)}
        april_rows = {row["test_name"]: row for row in parse_results(april_text)}
        self.assertEqual(find_report_date(january_text), date(2026, 1, 15))
        self.assertEqual(find_report_date(april_text), date(2026, 4, 15))
        self.assertEqual(january_rows["HDL Cholesterol"]["value"], 42)
        self.assertEqual(april_rows["HDL Cholesterol"]["value"], 45)
        self.assertEqual(january_rows["25-OH Vitamin D"]["value"], 16)
        self.assertEqual(april_rows["25-OH Vitamin D"]["value"], 22)
        self.assertEqual(january_rows["eGFR"]["value"], 98)
        self.assertEqual(april_rows["eGFR"]["value"], 101)
        self.assertEqual(set(january_rows) & {"Page", "Patient", "Sample"}, set())
        shared = set(january_rows) & set(april_rows)
        self.assertIn("Hemoglobin", shared)
        self.assertIn("HDL Cholesterol", shared)
        self.assertEqual(january_rows["Hemoglobin"]["test_key"], april_rows["Hemoglobin"]["test_key"])

    def test_unconfirmed_explanation_does_not_state_the_number_as_fact(self):
        note = explain_result(_Result())
        self.assertIn("not confirmed", note["text"].lower())
        self.assertNotIn("11.3", note["text"])


class _Result:
    test_key = "haemoglobin"
    test_name = "Haemoglobin"
    value = 11.3
    value_text = "11.3"
    unit = "g/dL"
    range_low = 12
    range_high = 15
    confirmed = False


class SuggestionTest(unittest.TestCase):
    def test_empty_log_has_no_suggestion_and_no_zero_nutrients(self):
        profile = _Profile()
        self.assertEqual(suggest(profile, [], [], set(), []), [])
        summary = analyse(profile, [], [])
        self.assertEqual(summary["food_entries"], 0)
        self.assertEqual(summary["foods_named"], [])
        self.assertIsNone(summary["totals"]["protein_g"])
        self.assertIn("No food is saved", summary["summary"])

    def test_roti_and_dall_count_as_one_entry_and_two_foods(self):
        summary = analyse(_Profile(), [_Food("2 roti-dall")], [])
        self.assertEqual(summary["food_entries"], 1)
        self.assertEqual(summary["foods_named"], ["roti", "dall"])
        self.assertIn("1 food entry", summary["summary"])
        self.assertIn("2 foods named", summary["summary"])
        self.assertIn("Add a weight in grams", summary["summary"])
        self.assertNotIn("0 g", summary["summary"])

    def test_the_same_food_is_counted_once(self):
        summary = analyse(_Profile(), [_Food("dal"), _Food("Dal")], [])
        self.assertEqual(summary["food_entries"], 2)
        self.assertEqual(summary["foods_named"], ["dal"])

    def test_saved_nutrients_are_totalled_and_missing_ones_stay_missing(self):
        known = _Food("dal", nutrient_source="database", grams=100, protein_g=9.0, fibre_g=0, energy_kcal=114)
        unknown = _Food("roti")
        summary = analyse(_Profile(), [known, unknown], [])
        self.assertEqual(summary["totals"]["protein_g"], 9.0)
        self.assertEqual(summary["totals"]["fibre_g"], 0)
        self.assertIsNone(summary["totals"]["fat_g"])
        self.assertIn("protein 9 g", summary["summary"])
        self.assertIn("fibre 0 g", summary["summary"])
        self.assertIn("fat is not recorded", summary["summary"])

    def test_allergy_removes_a_matching_idea(self):
        profile = _Profile(allergies="dal", food_likes="dal, palak")
        ideas = suggest(profile, [_Food("rice")], [], set(), ["dal"])
        titles = [idea["title"] for idea in ideas]
        self.assertNotIn("Masoor dal", titles)
        self.assertNotIn("Palak dal", titles)

    def test_a_liked_food_can_become_a_specific_dish(self):
        profile = _Profile(dietary_preference="vegetarian", food_likes="palak")
        ideas = suggest(profile, [_Food("2 roti-dall")], [], set(), [])
        self.assertEqual(ideas[0]["title"], "Palak dal")
        self.assertIn("roti", ideas[0]["reason"])
        self.assertIn("dall", ideas[0]["reason"])
        self.assertIn("not a finding", ideas[0]["reason"])
        self.assertIn("per 100 g", ideas[0]["nutrition_note"])
        self.assertIn("not multiplied", ideas[0]["nutrition_note"])
        self.assertEqual(ideas[0]["source"]["organization"], "USDA FoodData Central")

    def test_missing_likes_do_not_invent_a_vegetable_side(self):
        ideas = suggest(_Profile(food_likes=""), [_Food("2 roti-dall")], [], set(), [])
        self.assertEqual(ideas[0]["title"], "No dish chosen yet")
        self.assertNotIn("vegetable side", ideas[0]["title"].lower())

    def test_a_disliked_food_is_not_suggested_again(self):
        profile = _Profile(food_likes="palak")
        ideas = suggest(profile, [_Food("roti and dal")], [], {"palak dal"}, ["palak"])
        titles = [idea["title"] for idea in ideas]
        self.assertNotIn("Palak dal", titles)


class ActivityTest(unittest.TestCase):
    def test_missing_steps_stay_missing(self):
        summary = summarize_day([], [], [], [])
        self.assertIsNone(summary["steps"])
        self.assertIsNone(summary["sleep_minutes"])

    def test_sleep_minutes_use_the_saved_times(self):
        sleep = _Row(started_at=datetime(2026, 12, 2, 23, 0), ended_at=datetime(2026, 12, 3, 6, 30))
        summary = summarize_day([], [sleep], [], [])
        self.assertEqual(summary["sleep_minutes"], 450)

    def test_quiet_hours_can_cross_midnight(self):
        self.assertTrue(in_quiet_hours(23 * 60, "22:00", "07:00"))
        self.assertTrue(in_quiet_hours(6 * 60, "22:00", "07:00"))
        self.assertFalse(in_quiet_hours(21 * 60, "22:00", "07:00"))

    def test_reminder_waits_until_the_saved_time(self):
        self.assertFalse(reminder_is_due(20 * 60, "21:00", "", ""))
        self.assertTrue(reminder_is_due(21 * 60, "21:00", "", ""))
        self.assertFalse(reminder_is_due(23 * 60, "21:00", "22:00", "07:00"))

    def test_week_average_skips_blank_days(self):
        figures = week_figures([
            {"steps": 1000, "sleep_minutes": None, "exercise_minutes": 20},
            {"steps": None, "sleep_minutes": None, "exercise_minutes": None},
            {"steps": 3000, "sleep_minutes": 400, "exercise_minutes": None},
        ])
        self.assertEqual(figures["steps"], 2000)
        self.assertEqual(figures["steps_days"], 2)
        self.assertEqual(figures["sleep"], 400)
        self.assertEqual(figures["exercise"], 20)

    def test_dal_uses_the_saved_usda_lentils(self):
        matches = search_local("dal")
        self.assertEqual(matches[0]["code"], "usda:175254")
        self.assertEqual(matches[0]["per_100g"]["energy_kcal"], 114)
        self.assertEqual(matches[0]["per_100g"]["protein_g"], 9.02)


class VoiceMealTest(unittest.TestCase):
    def test_english_sentence_keeps_stated_amounts_and_asks_once(self):
        result = interpret_meal("I ate two rotis with dal and two boiled eggs for lunch.")
        self.assertEqual(result["meal_type"], "lunch")
        names = {item["name"]: item for item in result["foods"]}
        self.assertEqual(names["rotis"]["quantity"], 2)
        self.assertEqual(names["rotis"]["portion_status"], "stated")
        self.assertEqual(names["boiled eggs"]["quantity"], 2)
        self.assertIsNone(names["dal"]["quantity"])
        self.assertEqual(names["dal"]["portion_status"], "unknown")
        self.assertEqual(result["question"], "How much dal did you have?")
        self.assertIn("per 100 g", names["dal"]["nutrition_note"])
        self.assertEqual(names["rotis"]["nutrition_status"], "not_available")

    def test_telugu_script_breakfast(self):
        result = interpret_meal("లంచ్ లో రెండు రోటీ మరియు దాల్")
        self.assertEqual(result["meal_type"], "lunch")
        names = {item["name"]: item for item in result["foods"]}
        self.assertEqual(names["roti"]["quantity"], 2)
        self.assertEqual(names["dal"]["portion_status"], "unknown")

    def test_romanized_telugu_breakfast(self):
        result = interpret_meal("Morning 3 idli and sambar thinnanu.")
        self.assertEqual(result["meal_type"], "breakfast")
        names = {item["name"]: item for item in result["foods"]}
        self.assertEqual(names["idli"]["quantity"], 3)
        self.assertEqual(names["sambar"]["portion_status"], "unknown")
        self.assertNotIn("banana", names)

    def test_mixed_lunch_does_not_invent_a_quantity(self):
        result = interpret_meal("Na lunch lo rice, chicken curry and curd tinna.")
        self.assertEqual(result["meal_type"], "lunch")
        names = {item["name"]: item for item in result["foods"]}
        self.assertEqual(set(names), {"rice", "chicken curry", "curd"})
        self.assertTrue(all(item["portion_status"] == "unknown" for item in names.values()))
        self.assertEqual(result["question"], "How much rice did you have?")
        self.assertIsNone(names["rice"]["match"])
        self.assertEqual(names["curd"]["match"]["code"], "usda:2647437")

    def test_one_answer_fills_only_the_missing_food(self):
        first = interpret_meal("I ate two rotis with dal and two boiled eggs for lunch.")
        second = interpret_meal(first["transcript"], draft=first, answer="One medium bowl")
        dal = next(item for item in second["foods"] if item["name"] == "dal")
        eggs = next(item for item in second["foods"] if item["name"] == "boiled eggs")
        self.assertEqual(dal["quantity"], 1)
        self.assertEqual(dal["unit"], "bowl")
        self.assertEqual(dal["portion_status"], "stated")
        self.assertEqual(eggs["quantity"], 2)
        self.assertIsNone(second["question"])

    def test_model_food_that_was_not_spoken_is_rejected(self):
        rejected = accept_model_foods("I ate rice.", {"meal_type": "lunch", "foods": [{"name": "banana", "quantity": 1, "unit": "pieces"}]})
        self.assertIsNone(rejected)
        kept = accept_model_foods("I ate two rotis for lunch.", {"meal_type": "lunch", "foods": [{"name": "rotis", "quantity": 2, "unit": "pieces"}]})
        self.assertEqual(kept["foods"][0]["name"], "rotis")
        self.assertEqual(kept["foods"][0]["quantity"], 2)

    def test_water_and_steps_are_separate_from_food(self):
        result = interpret_meal("I drank around two litres of water today, slept for seven hours and walked 5000 steps.")
        self.assertEqual(result["foods"], [])
        self.assertEqual(result["daily"]["water_ml"], 2000)
        self.assertEqual(result["daily"]["steps"], 5000)
        self.assertIn("not prepared for saving", result["daily"]["sleep_note"])

    def test_stated_egg_count_uses_the_usda_large_egg(self):
        result = interpret_meal("I ate two boiled eggs for breakfast.")
        egg = result["foods"][0]
        self.assertEqual(egg["grams"], 100)
        self.assertEqual(egg["nutrition_status"], "estimated")
        self.assertEqual(egg["energy_kcal"], 155)
        self.assertIn("USDA 1 large hard-boiled egg", egg["nutrition_note"])

    def test_cup_of_dal_uses_the_usda_cup(self):
        result = interpret_meal("One cup of dal for lunch.")
        dal = next(item for item in result["foods"] if item["name"] == "dal")
        self.assertEqual(dal["grams"], 198)
        self.assertEqual(dal["nutrition_status"], "estimated")
        self.assertIsNone(next(item for item in interpret_meal("I ate dal for lunch.")["foods"] if item["name"] == "dal")["grams"])

    def test_insight_uses_saved_names_and_does_not_invent_a_total(self):
        note = meal_insight(["boiled eggs", "dal"], "Hemoglobin")
        self.assertIn("boiled eggs", note)
        self.assertIn("Hemoglobin", note)
        self.assertIn("not a diagnosis", note)
        self.assertIn("No food is saved", meal_insight([], None))


class _Row:
    def __init__(self, **values):
        self.__dict__.update(values)


class _Profile:
    def __init__(self, allergies="", dietary_preference="vegetarian", food_likes=""):
        self.allergies = allergies
        self.food_likes = food_likes
        self.food_dislikes = ""
        self.conditions = ""
        self.dietary_restrictions = ""
        self.dietary_preference = dietary_preference
        self.water_target_ml = None


class _Food:
    def __init__(self, name, **values):
        self.name = name
        self.nutrient_source = "manual"
        self.grams = None
        self.energy_kcal = None
        self.protein_g = None
        self.carbohydrate_g = None
        self.fat_g = None
        self.fibre_g = None
        self.__dict__.update(values)


if __name__ == "__main__":
    unittest.main()
