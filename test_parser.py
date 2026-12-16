import json
import os
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from parser import ALIASES, LawLink, detect


def task_example():
    task = Path(__file__).with_name("TASK.md").read_text(encoding="utf-8")
    return task.split('test_text = """', 1)[1].split('"""', 1)[0]


# Порядок полей совпадает с форматом ответа из задания.
EXAMPLE_LINKS = [
    (15, "374", "1", "1"),
    (13, "105", None, None),
    (0, None, "10", None),
    (13, "105", "5", None),
    (13, "158", "3", None),
    (5, "30", None, None),
    (13, "159", "4", "12"),
    (13, "228", "2", None),
    (15, "275", None, None),
    (8, "90", None, None),
    (10, "70", None, None),
    (6, "213", "1", None),
    (0, "20", "а", None),
    (984, "16", None, None),
    (330, "14", "2", None),
    (224, "19", None, None),
    (412, "9", "р", None),
    (284, "16", "1", None),
    (362, "22", "б", "2"),
    (332, "12", None, None),
    (249, "20", "3", None),
    *[(174, "14", "1", sub) for sub in ("4", "5", "6", "8")],
    (5, "34", "1", None),
    *[(15, "66", point, sub) for point in ("3.345", "23") for sub in ("а", "б", "с")],
    (17, "30.1", "3", None),
    (0, "211", None, None),
]


class DetectorTests(unittest.TestCase):
    def check(self, text, expected):
        links = detect(text)
        self.assertEqual(
            [(x.law_id, x.article, x.point_article, x.subpoint_article) for x in links],
            expected,
        )

    def test_full_example(self):
        self.check(task_example(), EXAMPLE_LINKS)

    def test_separate_subpoints(self):
        self.check("пп. 1, 2, 3 п. 2 ст. 3 НК РФ",
                   [(15, "3", "2", sub) for sub in ("1", "2", "3")])

    def test_typography(self):
        self.check('П.П. «а», "б" и в п.4.6\nст.43.2–6\u00a0СК РФ',
                   [(8, "43.2-6", "4.6", sub) for sub in ("а", "б", "в")])

    def test_letter_with_parenthesis(self):
        self.check("п. а) ст. 1 ГК РФ", [(5, "1", "а", None)])

    def test_multiple_articles(self):
        self.check("ст. ст. 1, 2.3 и 4 Гражданского процессуального кодекса РФ",
                   [(6, a, None, None) for a in ("1", "2.3", "4")])

    def test_shared_law(self):
        self.check("п. 1 ст. 2 и п. 3 ст. 4 АПК",
                   [(0, "2", "1", None), (0, "4", "3", None)])

    def test_repeated_parts(self):
        self.check("ч. 1 и ч. 2 ст. 3 УК РФ",
                   [(13, "3", "1", None), (13, "3", "2", None)])

    def test_point_in_part(self):
        self.check("пункт «а» части 2 статьи 105 УК РФ", [(13, "105", "2", "а")])

    def test_direct_order(self):
        self.check("ст. 3, п. 2, пп. б НК РФ", [(15, "3", "2", "б")])

    def test_ambiguous_number(self):
        self.check("ст. 9 ФЗ №152-ФЗ, ст. 10 Федерального закона от 11.11.2003 N 152-ФЗ",
                   [(330, "9", None, None), (367, "10", None, None)])
        self.check("ст. 14 закона о персональных данных", [(330, "14", None, None)])

    def test_preserve_repeated_mentions(self):
        self.check("ст.1 НК РФ; ст.1 НК РФ", [(15, "1", None, None)] * 2)

    def test_negative_examples(self):
        for text in ("", "   ", "Просто НК РФ", "по НК РФ", "часто 2 НК РФ", "Статья без номера УК РФ",
                     "ст. 37 ФЗ №20-456", "п. 1 ст. 5 рандомного кодекса",
                     "ст. 1 НКВД", "ст. 5 ссылается на ТК РФ", "ст. 2", "подп."):
            with self.subTest(text=text):
                self.check(text, [])

    def test_all_dictionary_names(self):
        # Для совпадающих строк используем первый ID из исходного файла.
        names = {}
        for law_id, variants in json.loads(ALIASES.read_text(encoding="utf-8")).items():
            for name in variants:
                names.setdefault(name, int(law_id))
        for name, law_id in names.items():
            self.assertEqual(detect("ст. 1 " + name),
                             [LawLink(law_id=law_id, article="1")], name)


URL = "http://localhost:8978"


def post(payload):
    request = Request(URL + "/detect", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=10) as response:
        return json.load(response)


@unittest.skipUnless(os.getenv("CHECK_API") == "1", "Для проверки контейнера задайте CHECK_API=1")
class ApiTests(unittest.TestCase):
    def test_health(self):
        with urlopen(URL + "/health", timeout=5) as response:
            self.assertEqual(json.load(response), {"status": "healthy"})

    def test_docs(self):
        with urlopen(URL + "/docs", timeout=5) as response:
            self.assertIn(b"SwaggerUIBundle", response.read())

    def test_example(self):
        keys = ("law_id", "article", "point_article", "subpoint_article")
        expected = [dict(zip(keys, row)) for row in EXAMPLE_LINKS]
        self.assertEqual(post({"text": task_example()}), {"links": expected})

    def test_empty(self):
        self.assertEqual(post({"text": ""}), {"links": []})

    def test_missing_text(self):
        with self.assertRaises(HTTPError) as error:
            post({})
        self.assertEqual(error.exception.code, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)
