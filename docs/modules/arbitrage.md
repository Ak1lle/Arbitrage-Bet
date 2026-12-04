# Arbitrage Engine

File: `src/football_quant/arbitrage/calculator.py`, `detector.py`.

## Formule
```
S = Σ 1/quota_i                   (lordo; netto con le quote effettive)
quota_eff = 1 + (quota − 1)(1 − commissione)
arbitraggio potenziale se S < 1
margine teorico = 1 − S
ROI teorico     = 1/S − 1
puntata_i       = T · (1/quota_eff_i) / S_netto
```
Per ogni classe di esiti (risultati in cui ogni gamba ha lo stesso esito: vince, perde,
rimborsata, mezza vincita, mezza perdita) si calcola ritorno, commissioni, costi fissi e profitto
**con le puntate arrotondate**. Il valore usato per decidere è il profitto minimo.

Limiti: `T ≤ min(max_i / w_i)`, `T ≥ max(min_i / w_i)`; se il minimo supera il massimo
l'opportunità non è eseguibile. Arrotondamento al taglio del bookmaker (mai oltre il massimo).

Mercati a 2, 3 o N esiti sono gestiti allo stesso modo.

## Detector
Per ogni evento in PRE_MATCH o LIVE e ogni insieme di copertura disponibile: miglior quota per
esito tra quelle `AVAILABLE`, preferendo quelle fresche. Se S lordo < 1 l'opportunità è creata e
passata alla validazione. Nessuna quota viene inventata: se un esito non ha quote, l'insieme non
esiste.
