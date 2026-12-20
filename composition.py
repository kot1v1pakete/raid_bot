"""Парсинг и форматирование составов рейда.

Формат текста: `количество класс` через пробел, классы-замены через «/»
(приоритет слева направо, основной класс — первый).

Пример: 4 мистик 3 сап 2 танк/вариор/лук 6 вариор/лук

Понимает склонения: «5мистов 5варов», «2 танка», «3 сапа» и т.п.
"""

import re

from config import CLASS_ALIASES

TOKEN_RE = re.compile(r"(\d+)\s*(?:шт\.?\s*)?([а-яё]+(?:/[а-яё]+)*)", re.IGNORECASE)

# Окончания, которые можно отбросить при поиске класса («танков» -> «танк»)
ENDINGS = ["ев", "ов", "ам", "ях", "ах", "ой", "ей", "ом", "ем", "ю", "у", "ы", "и", "а", "я", "ь"]


def normalize_class(name: str) -> str | None:
    name = name.strip().lower().replace("ё", "е")
    if name in CLASS_ALIASES:
        return CLASS_ALIASES[name]
    for end in ENDINGS:
        if len(name) > len(end) and name.endswith(end):
            base = name[: -len(end)]
            if base in CLASS_ALIASES:
                return CLASS_ALIASES[base]
    return None


def parse_slots(text: str) -> list[dict]:
    slots: list[dict] = []
    last_end = 0
    for m in TOKEN_RE.finditer(text):
        gap = text[last_end : m.start()]
        if gap.strip(" ,;\t"):
            raise ValueError(f"не понял часть «{gap.strip()}»")
        count = int(m.group(1))
        if not 1 <= count <= 30:
            raise ValueError(f"количество должно быть от 1 до 30: «{m.group(0).strip()}»")
        classes: list[str] = []
        for part in m.group(2).split("/"):
            cls = normalize_class(part)
            if cls is None:
                raise ValueError(f"неизвестный класс «{part}» в «{m.group(0).strip()}»")
            if cls not in classes:
                classes.append(cls)
        slots.append({"class": classes[0], "count": count, "allowed": classes})
        last_end = m.end()
    tail = text[last_end:].strip(" ,;\t")
    if tail:
        raise ValueError(f"не понял часть «{tail}»")
    if not slots:
        raise ValueError("состав пуст")
    return slots


def format_slots(slots: list[dict]) -> str:
    parts = []
    for s in slots:
        parts.append(f"{s['count']} {'/'.join(s['allowed'])}")
    return " ".join(parts)
