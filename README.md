# Stock & Sell-out Urgency Planner

Piccolo software desktop per **PMI di field marketing**: importi un CSV di stock e sell-out per punto vendita, lui ti dice **dove intervenire prima** e prepara il **panel visite della settimana successiva**.

🔒 **Privacy by design**: gira solo sul tuo PC. Niente cloud, niente account, nessuna connessione di rete. Zero dipendenze: basta Python 3.

![Dashboard](screenshots/dashboard.png)
![Panel settimanale](screenshots/panel.png)

## Cosa fa
1. **Forecast** del sell-out della prossima settimana (regressione lineare sulle ultime N settimane, +40% se c'è una promo)
2. **Anomaly detection**: segnala i crolli improvvisi di vendita (z-score) → probabile scaffale vuoto o perdita di visibilità
3. **Urgency score 0-100** per punto vendita: out of stock, giorni di copertura, trend, promo in arrivo, giorni dall'ultima visita
4. **Panel settimanale**: assegna i PV più urgenti ai field rep della zona, a inizio settimana, rispettando la capacità giornaliera
5. **Insight automatici** in linguaggio naturale + export CSV (apribili in Excel)

## Avvio
```bash
python app.py                 # app desktop: "Importa CSV" oppure "Usa dati demo"
python analyze.py mio.csv     # versione a riga di comando
```
Output in `output/`: `dashboard.html`, `panel.html`, `urgenze_pv.csv`, `panel_settimana.csv`.

## Formato CSV
Separatore `,` o `;` (rilevato in automatico). Una riga per punto vendita × SKU:

| store | zone | channel | sku | stock | promo_next_week | days_since_visit | w1 … wN |
|---|---|---|---|---|---|---|---|
| PV-01 | Nord-Ovest | Super | SKU-101 | 13 | 0 | 10 | sell-out settimanale (min 3 settimane) |

Zone e rep si configurano in cima ad `analyze.py` (`ZONES`, `CAPACITY_PER_DAY`, `MIN_SCORE`).

## Note
Tutti i dati in `data/` sono **sintetici** e generati casualmente: punti vendita, SKU e rep sono inventati. Progetto dimostrativo, nessun legame con aziende o dati reali.

Roadmap: pesi dello score configurabili, stagionalità nel forecast, ottimizzazione percorsi, insight con LLM locale (opzionale, sempre offline).
