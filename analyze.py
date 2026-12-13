"""Stock & Sell-out Urgency Planner - motore di analisi (uso: python analyze.py [mio_file.csv]).

Gira solo in locale, zero dipendenze (solo Python standard library).
1. Genera (o legge) dati stock/sell-out per punto vendita x SKU
2. Forecast del sell-out della prossima settimana (regressione lineare sulle ultime 8 settimane)
3. Rilevamento anomalie (calo improvviso vs media storica, z-score)
4. Urgency score 0-100 per punto vendita + motivazioni
5. Panel visite della settimana successiva per field rep (capacita' giornaliera)
Output: output/*.csv + output/dashboard.html + output/panel.html

Tutti i dati sono SINTETICI (punti vendita, SKU e rep inventati).
"""
import csv, random, statistics, datetime as dt, os, html

random.seed(42)
OUT = os.path.join(os.path.dirname(__file__), "output")
DATA = os.path.join(os.path.dirname(__file__), "data", "stock_sellout.csv")
WEEKS = 8
ZONES = {"Nord-Ovest": "Rep Alfa", "Nord-Est": "Rep Bravo", "Centro": "Rep Charlie", "Sud": "Rep Delta"}
CHANNELS = ["Iper", "Super", "Discount"]
SKUS = ["SKU-101 Snack salato", "SKU-102 Snack dolce", "SKU-201 Bevanda 1L",
        "SKU-202 Bevanda 0.5L", "SKU-301 Detergente", "SKU-401 Cura persona"]
CAPACITY_PER_DAY = 2          # visite/giorno per rep
MIN_SCORE = 25                # sotto questa soglia non si pianifica


# ---------- 1. dati ----------
def generate_data():
    rows = []
    for i in range(1, 41):
        zone = list(ZONES)[(i - 1) % 4]
        store, channel = f"PV-{i:02d}", random.choice(CHANNELS)
        last_visit = random.randint(3, 35)
        for sku in SKUS:
            base = random.randint(8, 60)
            trend = random.uniform(-0.12, 0.10)
            hist = [max(0, round(base * (1 + trend * w) + random.gauss(0, base * 0.12))) for w in range(WEEKS)]
            if random.random() < 0.08:            # crollo improvviso (scaffale vuoto / visibilita')
                hist[-1] = round(hist[-1] * 0.3)
            stock = max(0, round(base * random.uniform(0.0, 2.5))) if random.random() > 0.07 else 0
            promo = random.random() < 0.12
            rows.append(dict(store=store, zone=zone, channel=channel, sku=sku, stock=stock,
                             promo_next_week=int(promo), days_since_visit=last_visit,
                             **{f"w{w+1}": v for w, v in enumerate(hist)}))
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    with open(DATA, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)


REQUIRED = {"store", "zone", "channel", "sku", "stock", "promo_next_week", "days_since_visit"}
TEXT = ("store", "zone", "channel", "sku")


def load(path=None):
    """Legge un CSV locale (separatore , o ; rilevato in automatico). Nessun dato lascia il PC."""
    if path is None:
        path = DATA
        if not os.path.exists(DATA):
            generate_data()
    with open(path, encoding="utf-8-sig") as f:
        sample = f.read(4096); f.seek(0)
        dialect = csv.Sniffer().sniff(sample, delimiters=",;")
        rows = list(csv.DictReader(f, dialect=dialect))
    cols = set(rows[0]) if rows else set()
    weeks = sorted((c for c in cols if c[:1] == "w" and c[1:].isdigit()), key=lambda c: int(c[1:]))
    missing = REQUIRED - cols
    if missing or len(weeks) < 3:
        raise ValueError(f"CSV non valido. Colonne mancanti: {sorted(missing) or '-'}; servono almeno 3 settimane w1..wN")
    num = lambda v: int(float(str(v).replace(",", ".") or 0))
    return [dict({k: (r[k].strip() if k in TEXT else num(r[k])) for k in REQUIRED},
                 hist=[num(r[w]) for w in weeks]) for r in rows]


# ---------- 2-3. forecast + anomalie ----------
def forecast(hist):
    n = len(hist); xs = range(n); mx, my = (n - 1) / 2, statistics.mean(hist)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, hist)) / sum((x - mx) ** 2 for x in xs)
    return max(0.0, my + slope * (n - mx)), slope / my if my else 0


def analyze_row(r):
    hist = r["hist"]
    fc, trend = forecast(hist)
    if r["promo_next_week"]:
        fc *= 1.4
    prev = hist[:-1]; sd = statistics.pstdev(prev) or 1
    z = (hist[-1] - statistics.mean(prev)) / sd
    cover = r["stock"] / (fc / 7) if fc else 99
    score, why = 0, []
    if r["stock"] == 0 and fc > 0:   score += 45; why.append("Out of stock")
    elif cover < 4:                  score += 30; why.append(f"Copertura {cover:.1f}gg")
    elif cover < 7:                  score += 15; why.append(f"Copertura {cover:.1f}gg")
    if z < -2:                       score += 25; why.append("Crollo sell-out (anomalia)")
    if trend < -0.05:                score += 10; why.append("Trend in calo")
    if r["promo_next_week"] and cover < 10: score += 15; why.append("Promo in arrivo")
    return dict(r, forecast=round(fc), cover=round(cover, 1), z=round(z, 1), sku_score=min(score, 100), why=why)


# ---------- 4. score per punto vendita ----------
def store_scores(rows):
    by = {}
    for r in rows:
        by.setdefault(r["store"], []).append(r)
    out = []
    for store, items in by.items():
        items.sort(key=lambda x: -x["sku_score"])
        top = items[:3]
        visit = min(items[0]["days_since_visit"] / 30 * 15, 15)   # bonus se non visitato da tempo
        score = round(min(100, 0.6 * top[0]["sku_score"] + 0.25 * sum(t["sku_score"] for t in top[1:]) + visit))
        reasons = [f"{t['sku'].split()[0]}: {', '.join(t['why'])}" for t in top if t["why"]]
        out.append(dict(store=store, zone=items[0]["zone"], channel=items[0]["channel"], score=score,
                        days_since_visit=items[0]["days_since_visit"], reasons=reasons,
                        action=suggest(items)))
    return sorted(out, key=lambda s: -s["score"])


def suggest(items):
    w = " ".join(" ".join(i["why"]) for i in items[:3])
    if "Out of stock" in w: return "Riordino urgente + verifica scaffale"
    if "anomalia" in w:     return "Audit scaffale / visibilita'"
    if "Promo" in w:        return "Allestimento promo + check stock"
    if "Copertura" in w:    return "Sollecito riordino al PV"
    return "Visita di mantenimento"


# ---------- 5. panel settimana successiva ----------
def weekly_panel(stores, today=None):
    today = today or dt.date.today()
    monday = today + dt.timedelta(days=(7 - today.weekday()) or 7)
    days = [monday + dt.timedelta(d) for d in range(5)]
    panel = {rep: {d: [] for d in days} for rep in ZONES.values()}
    for s in stores:                                   # piu' urgente = prima possibile
        if s["score"] < MIN_SCORE: continue
        rep = ZONES[s["zone"]]
        for d in days:
            if len(panel[rep][d]) < CAPACITY_PER_DAY:
                panel[rep][d].append(s); break
    return days, panel


# ---------- insights (linguaggio naturale) ----------
def insights(rows, stores):
    zone_risk = {}
    for s in stores: zone_risk[s["zone"]] = zone_risk.get(s["zone"], 0) + s["score"]
    hot_zone = max(zone_risk, key=zone_risk.get)
    sku_oos = {}
    for r in rows:
        if r["stock"] == 0 or r["cover"] < 4: sku_oos[r["sku"]] = sku_oos.get(r["sku"], 0) + 1
    hot_sku = max(sku_oos, key=sku_oos.get)
    anomalies = [r for r in rows if r["z"] < -2]
    lost = sum(max(0, r["forecast"] - r["stock"]) for r in rows)
    return [
        f"<b>{hot_zone}</b> e' l'area con il rischio cumulato piu' alto: concentrare li' le prime visite.",
        f"<b>{hot_sku}</b> e' sotto copertura in {sku_oos[hot_sku]} punti vendita: possibile problema di riassortimento a monte.",
        f"{len(anomalies)} combinazioni PV/SKU mostrano un <b>crollo anomalo</b> del sell-out: probabile scaffale vuoto o perdita di visibilita'.",
        f"Pezzi a rischio vendita mancata la prossima settimana: <b>~{lost:,}</b>".replace(",", "."),
    ]


# ---------- output ----------
CSS = """body{font-family:Segoe UI,Arial,sans-serif;background:#f4f6f9;color:#1d2433;margin:0;padding:28px}
h1{margin:0;font-size:24px}.sub{color:#667085;margin:4px 0 20px}.kpis{display:flex;gap:14px;margin-bottom:18px}
.kpi{background:#fff;border-radius:10px;padding:14px 18px;flex:1;box-shadow:0 1px 3px #0001}.kpi b{display:block;font-size:26px}
.kpi span{color:#667085;font-size:13px}.card{background:#fff;border-radius:10px;padding:16px 18px;margin-bottom:16px;box-shadow:0 1px 3px #0001}
h2{font-size:16px;margin:0 0 10px}table{width:100%;border-collapse:collapse;font-size:13px}th{text-align:left;color:#667085;font-weight:600;border-bottom:1px solid #e4e7ec;padding:6px}
td{padding:6px;border-bottom:1px solid #f0f2f5;vertical-align:top}.b{display:inline-block;min-width:34px;text-align:center;border-radius:6px;padding:2px 6px;font-weight:700;color:#fff}
.hi{background:#d92d20}.md{background:#f79009}.lo{background:#12b76a}ul{margin:0;padding-left:18px;font-size:14px;line-height:1.6}
.grid td{width:18%;height:74px}.grid td:first-child{width:10%;font-weight:600}.v{border-left:4px solid;border-radius:6px;background:#f9fafb;padding:4px 6px;margin-bottom:4px;font-size:12px}
.foot{color:#98a2b3;font-size:11px;margin-top:8px}"""


def badge(s):
    return f'<span class="b {"hi" if s >= 60 else "md" if s >= 35 else "lo"}">{s}</span>'


def page(title, body):
    return f"<!DOCTYPE html><html lang='it'><head><meta charset='utf-8'><title>{title}</title><style>{CSS}</style></head><body>{body}" \
           f"<div class='foot'>Dati sintetici a scopo dimostrativo - Stock &amp; Sell-out Urgency Planner</div></body></html>"


def render(rows, stores, days, panel):
    e = html.escape
    oos = sum(1 for r in rows if r["stock"] == 0)
    critical = sum(1 for s in stores if s["score"] >= 60)
    planned = sum(len(v) for p in panel.values() for v in p.values())
    kpis = "".join(f"<div class='kpi'><b>{v}</b><span>{l}</span></div>" for v, l in
                   [(len(stores), "Punti vendita monitorati"), (oos, "Referenze in out of stock"),
                    (critical, "PV in urgenza alta"), (planned, "Visite pianificate sett. prossima")])
    trs = "".join(f"<tr><td>{badge(s['score'])}</td><td><b>{s['store']}</b><br>{s['zone']} - {s['channel']}</td>"
                  f"<td>{'<br>'.join(e(x) for x in s['reasons']) or '-'}</td><td>{s['days_since_visit']} gg</td>"
                  f"<td>{e(s['action'])}</td></tr>" for s in stores[:10])
    ins = "".join(f"<li>{i}</li>" for i in insights(rows, stores))
    dash = (f"<h1>Stock &amp; Sell-out - Dove intervenire prima</h1><div class='sub'>Analisi al {dt.date.today():%d/%m/%Y} - forecast + anomaly detection + urgency score</div>"
            f"<div class='kpis'>{kpis}</div><div class='card'><h2>Insight automatici</h2><ul>{ins}</ul></div>"
            f"<div class='card'><h2>Top 10 punti vendita per urgenza</h2><table><tr><th>Score</th><th>Punto vendita</th>"
            f"<th>Motivazioni (top SKU)</th><th>Ultima visita</th><th>Azione suggerita</th></tr>{trs}</table></div>")
    col = lambda s: "#d92d20" if s >= 60 else "#f79009" if s >= 35 else "#12b76a"
    gg = ["Lun", "Mar", "Mer", "Gio", "Ven"]
    head = "".join(f"<th>{gg[i]} {d:%d/%m}</th>" for i, d in enumerate(days))
    body = "".join(f"<tr><td>{rep}<br><span style='color:#667085;font-weight:400'>{z}</span></td>" +
                   "".join("<td>" + "".join(f"<div class='v' style='border-color:{col(s['score'])}'><b>{s['store']}</b> {s['score']}<br>{e(s['action'])}</div>"
                                            for s in panel[rep][d]) + "</td>" for d in days) + "</tr>"
                   for z, rep in ZONES.items())
    pan = (f"<h1>Panel visite - settimana {days[0]:%d/%m} - {days[-1]:%d/%m}</h1><div class='sub'>Pianificazione automatica per urgenza: "
           f"max {CAPACITY_PER_DAY} visite/giorno per rep, PV piu' urgenti a inizio settimana</div>"
           f"<div class='card'><table class='grid'><tr><th>Field rep</th>{head}</tr>{body}</table></div>")
    with open(os.path.join(OUT, "dashboard.html"), "w", encoding="utf-8") as f: f.write(page("Dashboard urgenze", dash))
    with open(os.path.join(OUT, "panel.html"), "w", encoding="utf-8") as f: f.write(page("Panel settimanale", pan))


def write_csv(name, rows, fields):
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";"); w.writerow(fields); w.writerows(rows)


def run(path=None):
    """Esegue l'intera pipeline e restituisce (stores, days, panel)."""
    os.makedirs(OUT, exist_ok=True)
    rows = [analyze_row(r) for r in load(path)]
    stores = store_scores(rows)
    days, panel = weekly_panel(stores)
    write_csv("urgenze_pv.csv", [[s["store"], s["zone"], s["channel"], s["score"], s["action"], " | ".join(s["reasons"])] for s in stores],
              ["PV", "Zona", "Canale", "Urgency score", "Azione", "Motivazioni"])
    write_csv("panel_settimana.csv", [[rep, f"{d:%Y-%m-%d}", s["store"], s["score"], s["action"]]
                                      for rep, p in panel.items() for d, v in p.items() for s in v],
              ["Rep", "Giorno", "PV", "Score", "Azione"])
    render(rows, stores, days, panel)
    return stores, days, panel


if __name__ == "__main__":
    import sys
    stores, _, _ = run(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"OK - {len(stores)} PV analizzati, output in {OUT}")
