"""Извлечение ссылок вида «пп. а, б п. 2 ст. 3 НК РФ»."""

import json
import re
from itertools import product
from pathlib import Path

from pydantic import BaseModel


class LawLink(BaseModel):
    law_id: int
    article: str | None = None
    point_article: str | None = None
    subpoint_article: str | None = None


def normalize(text: str) -> str:
    """Применяем одни и те же правила к справочнику и входному тексту."""
    text = " ".join(text.lower().replace("ё", "е").split())
    text = re.sub(r'[«»„“”‘’\']', '"', text)
    text = re.sub(r"[‑‐–—−]", "-", text)
    text = re.sub(r"\bcк\b", "ск", text)  # В словаре есть латинская C.
    text = re.sub(r"(?<!\w)(?:№|n|#) *(?=\d)", "№", text)
    text = re.sub(r"\bфз[ -]*(?=\d)", "фз №", text)
    text = re.sub(r"(от \d+\.\d+\.\d+) (?:г\.? )?(№[\w-]+)", r"\2 \1", text)
    # Например, «Налогового кодекса» и «Налоговый кодекс» дают одну основу.
    text = re.sub(r"(н|ск|ов)(ый|ий|ой|ого|ому|ым|им|ом)\b", r"\1", text)
    text = re.sub(r"\b(кодекс|закон|указ|стандарт)(а|у|е|ом)\b", r"\1", text)
    text = re.sub(r"\b(распоряжени|положени)(е|я|ю|и|ем)\b", r"\1", text)
    text = re.sub(r"\bоснов(ы|ам|ами|ах)? законодательства", "основы законодательства", text)
    return text.replace("федеральн закон", "закон")


ALIASES = Path(__file__).with_name("law_aliases.json")


def load_laws() -> dict[str, int]:
    laws = {}
    for law_id, names in json.loads(ALIASES.read_text(encoding="utf-8")).items():
        law_id = int(law_id)
        for name in names:
            name = normalize(name)
            laws.setdefault(name, law_id)
            if name == "коап рф":
                laws.setdefault("коап", law_id)
            if name.startswith("фз №"):
                laws.setdefault(name.removeprefix("фз "), law_id)  # №152-ФЗ
                laws.setdefault(name.removeprefix("фз №"), law_id)  # 152-ФЗ
                laws.setdefault(name.replace("-фз", "", 1), law_id)
            # Номер и дата могут встречаться без заголовка.
            prefix = name.split('"')[0].strip()
            if "№" in prefix and " от " in prefix:
                laws.setdefault(prefix, law_id)
            if prefix in ("закон", "фз"):
                laws.setdefault(name.replace('"', ""), law_id)
    return laws


LAWS = load_laws()
MAX_LENGTH = max(map(len, LAWS))
WORD = re.compile(r"[№\w]+(?:[./-]\w+)*|\S")


def find_law(text: str, start: int) -> tuple[int, int] | None:
    """Сохраняем самое длинное совпадение, чтобы учесть дату и заголовок."""
    best = None
    for word in WORD.finditer(text, start):
        if word.end() - start > MAX_LENGTH:
            break
        name = text[start:word.end()]
        if name in LAWS:
            best = LAWS[name], word.end()
    return best


# Один блок — маркер уровня и список значений, например «пп. 1, 2 и 3».
MARKER = (
    r"(?P<article>стать(?:я|и|е|ю|ей|ям|ями|ях)|статей|ст(?:\.? ?ст)?)|"
    r"(?P<part>част(?:ь|и|ью|ей|ям|ями|ях)|ч(?:\.? ?ч)?)|"
    r"(?P<subpoint>подп(?:ункт[а-я]*)?|п\.? ?п)|"
    r"(?P<point>пунк?т[а-я]*|п)"
)
VALUE = r'(?:\d+(?:\.\d+)*(?:-\d+)?|"[а-яa-z]"|[а-яa-z](?![\w.]))\)?'
SEPARATOR = r"(?: *, *(?:и )?| (?:и|или|либо) )"
BLOCK = re.compile(rf"\b(?:{MARKER})(?![а-яa-z])\.? *(?P<values>{VALUE}(?:{SEPARATOR}{VALUE})*) *")
GAP = re.compile(r",? *(?:(?:в|во|и|или|либо) )?")
ARTICLE, POINT, SUBPOINT = range(3)


def expand(blocks, law_id):
    """Разворачиваем списки. Общие статья и пункт стоят справа от подпунктов."""
    groups = []
    fields = [[None], [None], [None]]
    previous = -1
    # Встречается и прямая запись «ст. 3, п. 2, пп. б».
    if all(a[0] < b[0] for a, b in zip(blocks, blocks[1:])):
        blocks.reverse()
    for level, values in reversed(blocks):
        if level <= previous:
            # В «п. 1 ст. 2 и п. 3 ст. 4» сохраняем две отдельные пары.
            groups.append(fields)
            fields = fields[:level] + [[None]] * (3 - level)
        fields[level] = values
        previous = level
    groups.append(fields)
    for group in reversed(groups):
        for article, point, sub in product(*group):
            yield LawLink(law_id=law_id, article=article, point_article=point, subpoint_article=sub)


def detect(text: str) -> list[LawLink]:
    text = normalize(text)
    links, blocks = [], []
    end = 0
    previous_point = None
    for match in BLOCK.finditer(text):
        if match.start() < end:  # Указатель внутри уже найденного названия.
            continue
        if not GAP.fullmatch(text[end:match.start()]):
            blocks.clear()
        level = ARTICLE if match["article"] else POINT
        if match["subpoint"]:
            level = SUBPOINT
        if match["part"] and blocks and previous_point:
            blocks[-1] = SUBPOINT, blocks[-1][1]  # «п. а ч. 2» — пункт внутри части.
        previous_point = match["point"]
        values = re.split(SEPARATOR, match["values"].replace('"', "").replace(")", ""))
        blocks.append((level, values))
        end = match.end()
        law = find_law(text, end)
        if law:
            law_id, end = law
            links.extend(expand(blocks, law_id))
            blocks.clear()
    return links
