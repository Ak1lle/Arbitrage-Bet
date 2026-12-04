# outbox (perimetro F0)

`notify/outbox.write_outbox_event(session, signal_version=…, event_type=…, channel=…, payload=…,
created_at=…)` scrive un `outbox_event` nella **stessa transazione** della transizione del segnale
(errore se non c'è una transazione aperta). `event_id` è un UUID v4; il vincolo
UNIQUE `(signal_version_id, event_type, channel)` impedisce doppioni; il payload è JSON canonico.

F0 non contiene logica di invio: le tabelle `delivery` e `delivery_attempt` esistono solo come
schema. Consegna, retry, stato UNCERTAIN e Telegram sono in F2 (AC-F2-01…05; default proposto
ADR-027, non ancora deciso).
