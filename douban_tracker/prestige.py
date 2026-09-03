"""主创阵容监控: 参与过「豆瓣>7 且 烂番茄>90%」电影的人 = 名望主创;
名望主创参与的新片即使自身评分不达标也入榜."""
import json
import logging
from typing import Any

log = logging.getLogger("dmt.prestige")

PEOPLE_FILE = "prestige_people.json"
PEOPLE_VERSION = 4


def build_pass(store: Any, rt: Any, *, douban_rating_min: float = 7.0,
               rt_min: int = 90, limit: int = 60, fetch_actors=None) -> dict[str, int]:
    """对库内 豆瓣>douban_rating_min 且未检查过的电影查 RT; 命中的收录其导演+前4主演."""
    cands = store.prestige_candidates(douban_rating_min, limit)
    checked = hit = people = 0
    net_fail = 0
    for m in cands:
        if net_fail >= 3:
            log.warning("rt 连续网络失败, 本轮跳过其余")
            break
        try:
            sc = rt.score(m.get("en_title") or "", m.get("year"))
        except Exception as e:
            log.warning("rt score error %s: %s", m.get("zh_title"), e)
            net_fail += 1
            if net_fail >= 3:
                log.warning("rt 连续网络失败, 本轮跳过其余")
                break
            continue
        if sc is None:
            checked += 1  # 查无(条目不存在/无分数): 记为已检查, 防止反复重查
            store.add_prestige_film(m, None)
            net_fail = net_fail + 1 if rt.last_was_net_fail else 0
            continue
        net_fail = 0
        checked += 1
        store.add_prestige_film(m, sc)
        if sc >= rt_min:
            hit += 1
            actors = m.get("actors") or []
            if not actors and fetch_actors:
                try:
                    d = fetch_actors(m["douban_id"])
                    actors = (d or {}).get("actors") or []
                    m["actors"] = actors[:4]
                except Exception as e:
                    log.warning("actors refetch fail %s: %s", m["douban_id"], e)
            names = list(m.get("directors") or []) + list(actors)[:4]
            store.add_people(names, m, sc)
            people += len(names)
            log.info("prestige film: %s (%s) RT=%s +%d人", m.get("zh_title"), m.get("year"), sc, len(names))
    return {"candidates": len(cands), "checked": checked, "prestige_films": hit, "people_added": people}


def hit(store: Any, directors: list[str], actors: list[str]) -> list[dict]:
    names = list(directors or []) + list(actors or [])[:4]
    return store.people_hits(names)


def export_people(store: Any, state_dir) -> Any:
    rows = store.export_people()
    p = state_dir / PEOPLE_FILE
    p.write_text(json.dumps({"version": PEOPLE_VERSION, "count": len(rows), "people": rows},
                            ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def import_people(store: Any, state_dir) -> int:
    p = state_dir / PEOPLE_FILE
    if not p.exists():
        return 0
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        if int(doc.get("version") or 1) < PEOPLE_VERSION:
            log.info("people 文件版本过旧(v%s), 丢弃重建", doc.get("version"))
            store.clear_prestige()
            return 0
        return store.import_people(doc.get("people") or [])
    except Exception as e:
        log.warning("import people fail: %s", e)
        return 0
