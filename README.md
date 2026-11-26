# Drum Table

Una batteria elettronica che si suona mettendo dei segnaposto su una griglia: con il dito in aria, davanti alla fotocamera, oppure toccando lo schermo.

**Aprila qui: https://www.alessandropezzali.it/drum-table/**

Funziona nel browser su Mac, Windows, Android e iPhone/iPad. Non si installa niente.

## Come si usa

1. Alza il volume e apri il link.
2. Premi **AVVIA** e, quando il browser lo chiede, consenti l'uso della fotocamera.
3. Metti i segnaposto:
   - **tocco o mouse**: tocca una casella per mettere il pallino, toccala di nuovo per toglierlo;
   - **dito in aria**: mostra la mano, porta il cerchio giallo su una casella e unisci pollice e indice (pizzico).
4. La barra azzurra scorre sui 16 tempi e fa suonare i pallini che incontra.

Terzo modo, **oggetti su un foglio**: fissa il telefono sopra un foglio bianco, premi **Camera** (posteriore) e **Oggetti**, tocca i 4 angoli del foglio, premi **Vuoto** a foglio vuoto e appoggia monete o tappi nelle caselle.

Primo ritmo da provare: KICK sui tempi 1, 5, 9, 13 · SNARE su 5 e 13 · C-HAT su 3, 7, 11, 15.

## Installarla come app

- **Android e computer (Chrome, Edge):** pulsante **Installa app** in basso, oppure menu del browser → «Installa app».
- **iPhone e iPad (Safari):** Condividi → **Aggiungi alla schermata Home**.
- **Mac (Safari):** File → **Aggiungi al Dock**.

L'app si aggiorna da sola: ogni volta che viene aperta con internet carica l'ultima versione. Dopo il primo avvio funziona anche senza internet.

## Pulsanti

| Pulsante | Cosa fa |
| --- | --- |
| Pausa / Suona | Ferma e fa ripartire il ritmo |
| Registra / Ferma | Registra un video con l'audio e lo fa scaricare o condividere |
| Privacy | `volti` copre i volti, `tutto` sfoca l'intera immagine, `spenta` non copre niente |
| Dito | Accende o spegne il riconoscimento della mano |
| Camera | Passa dalla fotocamera frontale a quella posteriore |
| Oggetti | Accende il modo "oggetti su un foglio"; compaiono **Vuoto** e **Rifai angoli** |
| − / + | Velocità (BPM) |
| Svuota | Toglie tutti i pallini |
| Salva / Carica | Conserva il ritmo su quel dispositivo e lo riprende |

Da tastiera: Spazio = registra, P = privacy, X = svuota, + e − = velocità, D = dito.

## Privacy

- Le immagini della fotocamera vengono elaborate sul dispositivo e non vengono inviate a nessun server.
- All'avvio i volti sono oscurati. Finché il riconoscimento dei volti non è pronto, l'immagine è tutta sfocata.
- Il riconoscimento dei volti può sbagliare (volto di profilo, inclinato o coperto). Prima di pubblicare un video usa **Privacy: tutto** oppure riguardalo per intero.

## Versione Python (Mac e Windows)

Nella cartella `python/` c'è la versione da computer, con in più il modo "oggetti sul tavolo".

```
python3 -m pip install opencv-python numpy pygame mediapipe imageio-ffmpeg
python3 python/sequencer.py
```

## Note tecniche

- Una sola pagina, `index.html`, senza build.
- Riconoscimento di mano e volti: [MediaPipe Tasks Vision](https://github.com/google-ai-edge/mediapipe) 0.10.32 (licenza Apache 2.0), incluso in `vendor/`. I modelli vengono scaricati dai server di Google al primo avvio.
- Suoni sintetizzati con Web Audio, registrazione con MediaRecorder.
- La fotocamera richiede una pagina servita in https.

Idea ispirata a un video di @bongyunng.
