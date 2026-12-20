"""Подбор игроков под составы рейда.

Правила:
- учитываются только герои выбранного рейда;
- класс важен: сначала слот заполняется героем нужного класса, затем заменами
  по порядку из состава; внутри класса — по уровню (выше лучше, при нехватке
  берутся меньшие уровни);
- в одном составе игрок занимает максимум один слот;
- один персонаж используется не более одного раза за весь рейд;
- бот ищет ОПТИМАЛЬНУЮ расстановку (min-cost max-flow): если у игрока несколько
  персонажей, бот решает, кого в какой слот поставить, чтобы заполнить
  максимум слотов, а не просто берёт первого попавшегося по порядку.
"""

from collections import deque

INF = float("inf")


def _char_cost(ch: dict, allowed: list[str], gi: int) -> int | None:
    """Стоимость героя для слота: приоритет группы (раньше в составе — важнее),
    затем класс (по порядку в allowed), затем уровень."""
    if ch["class"] not in allowed:
        return None
    return gi * 300 + allowed.index(ch["class"]) * 100 + (99 - ch["level"])


def _best_char(chars: list[dict], allowed: list[str], gi: int) -> dict | None:
    best = None
    best_cost = None
    for ch in chars:
        cost = _char_cost(ch, allowed, gi)
        if cost is None:
            continue
        if best_cost is None or cost < best_cost:
            best = ch
            best_cost = cost
    return best


def _min_cost_max_flow(n: int, src: int, snk: int, edges: list[tuple]) -> list[tuple]:
    """Максимальный поток минимальной стоимости. Возвращает список (u, v) для рёбер игрок→слот."""
    graph = [[] for _ in range(n)]
    to: list[int] = []
    cap: list[int] = []
    cost: list[int] = []
    ps_edges: list[tuple] = []  # (индекс прямого ребра, u, v) для рёбер игрок→слот

    def add_edge(u: int, v: int, c: int, w: int) -> None:
        graph[u].append(len(to))
        to.append(v)
        cap.append(c)
        cost.append(w)
        graph[v].append(len(to))
        to.append(u)
        cap.append(0)
        cost.append(-w)

    for u, v, c, w in edges:
        if u != src and v != snk:
            ps_edges.append((len(to), u, v))
        add_edge(u, v, c, w)

    while True:
        # SPFA (Беллман-Форд с очередью) — ищем кратчайший путь источник→сток
        dist = [INF] * n
        dist[src] = 0
        inq = [False] * n
        prev_v = [-1] * n
        prev_e = [-1] * n
        q = deque([src])
        inq[src] = True
        while q:
            u = q.popleft()
            inq[u] = False
            for ei in graph[u]:
                if cap[ei] <= 0:
                    continue
                v = to[ei]
                nd = dist[u] + cost[ei]
                if nd < dist[v]:
                    dist[v] = nd
                    prev_v[v] = u
                    prev_e[v] = ei
                    if not inq[v]:
                        q.append(v)
                        inq[v] = True
        if dist[snk] == INF:
            break
        # пропускаем одну единицу потока по найденному пути
        v = snk
        while v != src:
            ei = prev_e[v]
            u = prev_v[v]
            cap[ei] -= 1
            cap[ei ^ 1] += 1
            v = u
    # итоговые назначения: прямые рёбра игрок→слот с исчерпанной ёмкостью
    return [(u, v) for (ei, u, v) in ps_edges if cap[ei] == 0]


def build_lineups(players: list[dict], compositions: list[dict], raid_key: str) -> list[dict]:
    """Собирает пати для рейда raid_key. Возвращает список результатов по каждому составу."""
    used_char_ids: set[int] = set()  # персонажи, занятые в предыдущих составах
    lineups = []
    for comp in compositions:
        # доступные игроки и их свободные герои этого рейда
        pool = []
        for p in players:
            chars = [
                c for c in p["chars"] if c["raid"] == raid_key and c["id"] not in used_char_ids
            ]
            if chars:
                pool.append({"id": p["id"], "nickname": p["nickname"], "chars": chars})

        # слоты состава с привязкой к группам
        slot_group: list[int] = []
        slot_defs: list[dict] = []
        for gi, g in enumerate(comp["slots"]):
            for _ in range(g["count"]):
                slot_group.append(gi)
                slot_defs.append({"label": g["class"], "allowed": g["allowed"], "gi": gi})

        P = len(pool)
        S = len(slot_defs)
        src = 0
        snk = P + S + 1

        # сеть: источник → игрок (1) → слот (1) → сток
        edges: list[tuple] = []
        for i in range(P):
            edges.append((src, 1 + i, 1, 0))
        for j in range(S):
            edges.append((P + 1 + j, snk, 1, 0))
        best_char_map: dict[tuple, dict] = {}
        for i, p in enumerate(pool):
            for j, s in enumerate(slot_defs):
                ch = _best_char(p["chars"], s["allowed"], s["gi"])
                if ch is not None:
                    edges.append((1 + i, P + 1 + j, 1, _char_cost(ch, s["allowed"], s["gi"])))
                    best_char_map[(i, j)] = ch

        used = _min_cost_max_flow(snk + 1, src, snk, edges)
        assign: dict[int, int] = {}
        for u, v in used:
            assign[v - P - 1] = u - 1

        groups = []
        missing: list[str] = []
        for gi, g in enumerate(comp["slots"]):
            taken = []
            for j, group_idx in enumerate(slot_group):
                if group_idx != gi:
                    continue
                if j in assign:
                    i = assign[j]
                    ch = best_char_map[(i, j)]
                    used_char_ids.add(ch["id"])
                    taken.append(
                        {
                            "nickname": pool[i]["nickname"],
                            "class": ch["class"],
                            "level": ch["level"],
                        }
                    )
            for _ in range(g["count"] - len(taken)):
                missing.append(g["class"])
            groups.append(
                {
                    "label": g["class"],
                    "allowed": g["allowed"],
                    "count": g["count"],
                    "taken": taken,
                }
            )

        leftover = [
            {"nickname": p["nickname"], "class": c["class"], "level": c["level"]}
            for p in players
            for c in p["chars"]
            if c["raid"] == raid_key and c["id"] not in used_char_ids
        ]
        lineups.append(
            {
                "name": comp["name"],
                "groups": groups,
                "missing": missing,
                "leftover": leftover,
                "total": sum(len(g["taken"]) for g in groups),
            }
        )
    return lineups
