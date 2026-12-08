"""Пазлы «Собери код» (Parsons problems) для уроков Python.

Ученик видит, что программа должна вывести, и касанием собирает её из готовых строк —
печатать на телефоне не нужно. Отступы уже «вшиты» в строки.

Запуск:  python tools/parsons.py   → webapp/parsons.js
Скрипт сам выполняет каждую программу: считает вывод и находит ВСЕ порядки строк,
которые дают тот же результат (например, две независимые строки `a = 1` и `b = 2`
можно поставить в любом порядке). Если в задаче есть строка с данными, для неё можно
задать запасные значения (alts) — тогда порядок засчитывается, только если программа
верна и на них тоже (чтобы «случайно правильный» код не проходил).
"""
import contextlib
import io
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# lines — верная программа по порядку; extra — лишние строки-ловушки; alts — {строка: [замены для проверки]}
# kk — то же на казахском (если в коде есть текст); иначе берётся ru
P = {
    "ps1": {
        "ru": {"lines": ['print("Привет!")', 'print("Мне 12 лет")', 'print(5 + 7)'], "extra": ['print("5 + 7")']},
        "kk": {"lines": ['print("Сәлем!")', 'print("Маған 12 жас")', 'print(5 + 7)'], "extra": ['print("5 + 7")']},
    },
    "ps2": {
        "ru": {"lines": ['name = "Аня"', 'age = 12', 'print(name, age + 1)'], "extra": ['print("name", age)']},
        "kk": {"lines": ['name = "Аружан"', 'age = 12', 'print(name, age + 1)'], "extra": ['print("name", age)']},
    },
    "ps4": {
        "ru": {"lines": ['a = 17', 'b = 5', 'print(a // b)', 'print(a % b)'], "extra": ['print(a / b)']},
    },
    "pl1": {
        "ru": {"lines": ['mark = 4', 'if mark == 5:', '    print("Отлично")', 'elif mark == 4:', '    print("Хорошо")',
                         'else:', '    print("Повтори тему")'],
               "extra": ['if mark = 5:'], "alts": {"mark = 4": ["mark = 5", "mark = 2"]}},
        "kk": {"lines": ['mark = 4', 'if mark == 5:', '    print("Өте жақсы")', 'elif mark == 4:', '    print("Жақсы")',
                         'else:', '    print("Тақырыпты қайтала")'],
               "extra": ['if mark = 5:'], "alts": {"mark = 4": ["mark = 5", "mark = 2"]}},
    },
    "pl2": {
        "ru": {"lines": ['total = 0', 'for i in range(1, 6):', '    total += i', 'print(total)'], "extra": ['    print(total)']},
    },
    "pl3": {
        "ru": {"lines": ['n = 1', 'while n < 50:', '    n = n * 2', 'print(n)'], "extra": ['while n > 50:'],
               "alts": {"n = 1": ["n = 3"]}},
    },
    "pl4": {
        "ru": {"lines": ['marks = [5, 3, 4]', 'marks.append(5)', 'print(len(marks))', 'print(max(marks))'], "extra": ['marks.add(5)']},
    },
    "i8_nested": {
        "ru": {"lines": ['for i in range(1, 4):', '    for j in range(i):', '        print("*", end="")', '    print()'],
               "extra": ['    for j in range(4):']},
    },
    "pp1": {
        "ru": {"lines": ['def square(x):', '    return x * x', 'print(square(3))', 'print(square(5))'], "extra": ['    print(x * x)']},
    },
    "pp2": {
        "ru": {"lines": ['word = "шалаш"', 'if word == word[::-1]:', '    print("Палиндром")', 'else:', '    print("Не палиндром")'],
               "extra": ['if word == word.upper():'], "alts": {'word = "шалаш"': ['word = "окно"']}},
        "kk": {"lines": ['word = "қазақ"', 'if word == word[::-1]:', '    print("Палиндром")', 'else:', '    print("Палиндром емес")'],
               "extra": ['if word == word.upper():'], "alts": {'word = "қазақ"': ['word = "мектеп"']}},
    },
    "pp3": {
        "ru": {"lines": ['ages = {"Аня": 12}', 'ages["Олжас"] = 13', 'print(len(ages))', 'print(ages["Олжас"])'], "extra": ['print(ages[13])']},
        "kk": {"lines": ['ages = {"Аружан": 12}', 'ages["Олжас"] = 13', 'print(len(ages))', 'print(ages["Олжас"])'], "extra": ['print(ages[13])']},
    },
    "pp4": {
        "ru": {"lines": ['nums = [7, 9, 12, 5, 6]', 'cnt = 0', 'for x in nums:', '    if x % 3 == 0:', '        cnt += 1', 'print(cnt)'],
               "extra": ['    if x % 3 == 1:'], "alts": {'nums = [7, 9, 12, 5, 6]': ['nums = [3, 4, 30]']}},
    },
    "al2": {
        "ru": {"lines": ['a = [4, 1, 3]', 'for i in range(len(a)):', '    for j in range(len(a) - 1):', '        if a[j] > a[j + 1]:',
                         '            a[j], a[j + 1] = a[j + 1], a[j]', 'print(a)'],
               "extra": ['        if a[j] < a[j + 1]:'], "alts": {'a = [4, 1, 3]': ['a = [9, 7, 5, 2]', 'a = [2, 8, 1, 6]']}},
    },
    "al3": {
        "ru": {"lines": ['def fact(n):', '    if n <= 1:', '        return 1', '    return n * fact(n - 1)', 'print(fact(5))'],
               "extra": ['    return n * fact(n)']},
    },
    "al4": {
        "ru": {"lines": ['a, x = [2, 5, 8, 12, 16], 12', 'left, right = 0, len(a) - 1', 'while left <= right:',
                         '    mid = (left + right) // 2', '    if a[mid] < x:', '        left = mid + 1', '    else:',
                         '        right = mid - 1', 'print(left)'],
               "extra": ['while left < right:'],
               "alts": {'a, x = [2, 5, 8, 12, 16], 12': ['a, x = [1, 3, 5, 7, 9, 11], 3', 'a, x = [4, 6, 10], 10']}},
    },
    "i11_oop": {
        "ru": {"lines": ['class Cat:', '    def __init__(self, name):', '        self.name = name', '    def hello(self):',
                         '        print("Мяу, я", self.name)', 'c = Cat("Барсик")', 'c.hello()'],
               "extra": ['    def hello():']},
        "kk": {"lines": ['class Cat:', '    def __init__(self, name):', '        self.name = name', '    def hello(self):',
                         '        print("Мияу, мен", self.name)', 'c = Cat("Барсик")', 'c.hello()'],
               "extra": ['    def hello():']},
    },
}


class Stop(Exception):
    pass


def run(src: str):
    """Выполняет программу и возвращает её вывод или None (ошибка, зацикливание)."""
    try:
        code = compile(src, "<p>", "exec")
    except SyntaxError:
        return None
    steps = [0]

    def tracer(frame, event, arg):
        if event == "line":
            steps[0] += 1
            if steps[0] > 20000:
                raise Stop
        return tracer

    out = io.StringIO()
    sys.settrace(tracer)
    try:
        with contextlib.redirect_stdout(out):
            exec(code, {"__name__": "__p__"})
    except BaseException:  # noqa: BLE001 — любая ошибка = программа неверна
        return None
    finally:
        sys.settrace(None)
    return out.getvalue()


def indent_ok(seq):
    """Быстрый отсев: отступ не может вырасти больше чем на уровень, и только после строки с «:»."""
    prev, colon = 0, False
    for s in seq:
        d = (len(s) - len(s.lstrip())) // 4
        if d > prev + (1 if colon else 0) or (colon and d != prev + 1):
            return False
        prev, colon = d, s.rstrip().endswith(":")
    return not colon


def solve(p):
    lines, alts = p["lines"], p.get("alts", {})
    variants = [lines] + [[a if s == k else s for s in lines] for k, v in alts.items() for a in v]
    want = [run("\n".join(v)) for v in variants]
    assert all(w is not None and w for w in want), ("программа не работает", lines)
    ok = set()
    for perm in itertools.permutations(range(len(lines))):
        seq = [lines[i] for i in perm]
        if not indent_ok(seq):
            continue
        good = True
        for v, w in zip(variants, want):
            sub = dict(zip(lines, v))
            if run("\n".join(sub[s] for s in seq)) != w:
                good = False
                break
        if good:
            ok.add(tuple(seq))
    assert tuple(lines) in ok
    for e in p.get("extra", []):   # ловушка не должна давать верный результат вместо своей «пары»
        assert e not in lines
    return {"lines": lines, "extra": p.get("extra", []), "output": want[0].rstrip("\n"),
            "accept": sorted([[lines.index(s) for s in seq] for seq in ok])}


def main():
    out = {}
    for lid, langs in P.items():
        out[lid] = {lang: solve(langs.get(lang, langs["ru"])) for lang in ("ru", "kk")}
        print(lid, "ru:", len(out[lid]["ru"]["accept"]), "порядков,", "вывод:", out[lid]["ru"]["output"].replace("\n", " | "))
    js = ("/* Пазлы «Собери код». Файл создан tools/parsons.py — правьте там. */\n"
          "window.PARSONS = " + json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ";\n")
    (ROOT / "webapp" / "parsons.js").write_text(js, encoding="utf-8")
    print("webapp/parsons.js:", len(js), "байт")


if __name__ == "__main__":
    main()
