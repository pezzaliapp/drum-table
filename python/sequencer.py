"""
TAVOLO DRUM SEQUENCER - fiches + griglia + webcam

Installazione (una volta):
    pip install opencv-python numpy pygame

Avvio:
    python3 sequencer.py            # webcam del PC (camera 0)
    python3 sequencer.py 1          # un'altra camera
    python3 sequencer.py http://192.168.1.20:8080/video   # telefono (es. app "IP Webcam")

NON serve stampare niente: la griglia 8 colonne (suoni) x 16 righe (step) viene
disegnata dal programma sull'immagine della camera, dentro i 4 angoli che clicchi.
Basta una superficie chiara (un foglio bianco, il tavolo) e dei piccoli oggetti.
Colonne da sinistra: KICK SNARE CLAP C-HAT O-HAT LO-TOM HI-TOM BLIP.
Lo step 1 e' la riga piu' vicina a te.

Uso:
  1. Clicca i 4 angoli della griglia in quest'ordine:
       vicino-sinistra (KICK, step 1) -> vicino-destra (BLIP, step 1)
       -> lontano-destra (BLIP, step 16) -> lontano-sinistra (KICK, step 16)
  2. Con la griglia VUOTA premi  V  (memorizza il vuoto).
  3. Appoggia fiches, tappi o monete: il groove parte da solo.

TRE MODI PER SUONARE:
  DITO (tasto D): la griglia copre tutta l'immagine. Muovi la mano: il cursore sta tra
     pollice e indice. Pizzica (unisci pollice e indice) per mettere un segnaposto,
     pizzica di nuovo sulla stessa cella per toglierlo. Serve: python3 -m pip install mediapipe
  A) MOUSE: clicca una cella nel pannello "Griglia" per accenderla o spegnerla.
  B) CAMERA: oggetti appoggiati su una superficie ferma inquadrata dalla camera.

REGISTRARE:  SPAZIO avvia e ferma. Il video (con audio) finisce nella cartella del programma.
             Per l'audio nel video serve: python3 -m pip install imageio-ffmpeg
PRIVACY:     P cambia tra VOLTI OSCURATI (all'avvio), TUTTO SFOCATO, SPENTA.
GROOVE:      S salva i segnaposto, L li ricarica.

Tasti:  X = svuota le celle del mouse   C = camera si/no
        V = memorizza griglia vuota   R = rifai gli angoli
        + / - = BPM                   [ / ] = sensibilita'   Q = esci
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import wave

import cv2
import numpy as np
import pygame

N_SUONI, N_STEP = 8, 16
CELLA = 40                                   # pixel per cella nella vista raddrizzata
LARG, ALT = N_SUONI * CELLA, N_STEP * CELLA
NOMI = ["KICK", "SNARE", "CLAP", "C-HAT", "O-HAT", "LO-TOM", "HI-TOM", "BLIP"]
SR = 44100

stato = {"bpm": 110, "soglia": 25, "step": 0, "attivo": True, "camera": True, "avviso": "", "dito": False, "nota": "", "nota_fino": 0}
griglia = np.zeros((N_STEP, N_SUONI), dtype=bool)   # griglia[step, suono] = quello che suona
manuale = np.zeros((N_STEP, N_SUONI), dtype=bool)   # celle accese col mouse
angoli = []
ONDE = []                                            # forme d'onda dei suoni (per registrare l'audio)
CARTELLA = os.path.dirname(os.path.abspath(__file__))


def nota(testo, secondi=4):
    """Messaggio breve mostrato sullo schermo e nel Terminale."""
    stato["nota"], stato["nota_fino"] = testo, time.time() + secondi
    print(">>> " + testo)


# ---------------------------------------------------------------- suoni
def crea_suoni():
    rng = np.random.default_rng(3)

    def env(n, d):
        return np.exp(-np.arange(n) / (SR * d))

    def sweep(f0, f1, dur, dec):
        n = int(SR * dur)
        t = np.arange(n) / SR
        f = f1 + (f0 - f1) * np.exp(-t / (dur * 0.18))
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, dec)

    def rumore(dur, dec, hp=1):
        x = rng.standard_normal(int(SR * dur))
        for _ in range(hp):
            x = np.diff(x, prepend=0)
        return x / np.max(np.abs(x)) * env(len(x), dec)

    def blip(f=880):
        t = np.arange(int(SR * 0.12)) / SR
        return np.sin(2 * np.pi * f * t) * env(len(t), 0.035)

    def clap():
        x = np.zeros(int(SR * 0.3))
        for o, dec in ((0, 0.012), (0.011, 0.012), (0.023, 0.07)):
            b = rumore(0.2, dec)
            i = int(o * SR)
            x[i:i + len(b)] += b
        return x

    onde = [
        sweep(160, 45, 0.35, 0.11),                                  # KICK
        rumore(0.25, 0.06) * 0.5 + sweep(220, 170, 0.25, 0.05) * 0.4,  # SNARE
        clap() * 0.45,                                               # CLAP
        rumore(0.08, 0.012, 2) * 0.3,                                # C-HAT
        rumore(0.4, 0.09, 2) * 0.3,                                  # O-HAT
        sweep(130, 85, 0.35, 0.12) * 0.7,                            # LO-TOM
        sweep(220, 150, 0.3, 0.1) * 0.6,                             # HI-TOM
        blip() * 0.4,                                                # BLIP
    ]
    ONDE[:] = onde
    suoni = []
    for o in onde:
        a = (np.clip(o, -1, 1) * 30000).astype(np.int16)
        suoni.append(pygame.sndarray.make_sound(np.ascontiguousarray(np.column_stack([a, a]))))
    return suoni


# ---------------------------------------------------------------- visione
def raddrizza(frame, pts):
    """Trasforma la griglia vista in prospettiva in un rettangolo LARG x ALT (grigio)."""
    dst = np.float32([[0, ALT], [LARG, ALT], [LARG, 0], [0, 0]])
    M = cv2.getPerspectiveTransform(np.float32(pts), dst)
    g = cv2.warpPerspective(frame, M, (LARG, ALT))
    g = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(g, (5, 5), 0)


def rileva(g, vuoto, soglia):
    """Una cella e' piena se il suo centro e' diverso dalla griglia vuota."""
    diff = g.astype(np.int16) - vuoto.astype(np.int16)
    diff = np.abs(diff - np.median(diff))    # ignora i cambi di luce generali (esposizione automatica)
    out = np.zeros((N_STEP, N_SUONI), dtype=bool)
    m = CELLA // 4
    for s in range(N_STEP):
        r = N_STEP - 1 - s                   # step 1 in basso
        for i in range(N_SUONI):
            cella = diff[r * CELLA + m:(r + 1) * CELLA - m, i * CELLA + m:(i + 1) * CELLA - m]
            out[s, i] = cella.mean() > soglia
    return out


def disegna_griglia(vista, pts):
    """Disegna sull'immagine della camera la griglia, la barra e le celle piene."""
    dst = np.float32([[0, ALT], [LARG, ALT], [LARG, 0], [0, 0]])
    Minv = cv2.getPerspectiveTransform(dst, np.float32(pts))

    def pr(punti):
        return np.int32(cv2.perspectiveTransform(np.float32([punti]), Minv)[0])

    r = N_STEP - 1 - stato["step"]
    sopra = vista.copy()
    cv2.fillPoly(sopra, [pr([(0, r * CELLA), (LARG, r * CELLA), (LARG, (r + 1) * CELLA), (0, (r + 1) * CELLA)])], (255, 200, 90))
    cv2.addWeighted(sopra, 0.45, vista, 0.55, 0, vista)
    for i in range(N_SUONI + 1):
        a, b = pr([(i * CELLA, 0), (i * CELLA, ALT)])
        cv2.line(vista, tuple(map(int, a)), tuple(map(int, b)), (255, 255, 255), 1)
    for s in range(N_STEP + 1):
        a, b = pr([(0, s * CELLA), (LARG, s * CELLA)])
        cv2.line(vista, tuple(map(int, a)), tuple(map(int, b)), (255, 255, 255), 2 if s % 4 == 0 else 1)
    for s in range(N_STEP):
        for i in range(N_SUONI):
            if griglia[s, i]:
                y = (N_STEP - 1 - s) * CELLA
                cv2.polylines(vista, [pr([(i * CELLA, y), ((i + 1) * CELLA, y), ((i + 1) * CELLA, y + CELLA), (i * CELLA, y + CELLA)])], True, (80, 255, 120), 3)
    a, b = pr([(0, ALT), (LARG, ALT)])
    if abs(int(b[0]) - int(a[0])) / N_SUONI >= 55:           # scrive i nomi solo se c'e' spazio
        for i, nome in enumerate(NOMI):
            x, y = pr([((i + 0.08) * CELLA, ALT + CELLA * 0.7)])[0]
            cv2.putText(vista, nome, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 3)
            cv2.putText(vista, nome, (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 230, 150), 1)


SW, SH, SX, SY = 50, 38, 44, 84                  # schema: cella, margini
def schema():
    """Pannello chiaro: quali celle sono piene e quali suoni stanno partendo."""
    im = np.full((SY + N_STEP * SH + 62, SX + N_SUONI * SW + 14, 3), 32, np.uint8)
    step = stato["step"]
    r = N_STEP - 1 - step
    cv2.rectangle(im, (SX, SY + r * SH), (SX + N_SUONI * SW, SY + (r + 1) * SH), (120, 90, 30), -1)
    for i in range(N_SUONI + 1):
        cv2.line(im, (SX + i * SW, SY), (SX + i * SW, SY + N_STEP * SH), (110, 110, 110), 1)
    for j in range(N_STEP + 1):
        cv2.line(im, (SX, SY + j * SH), (SX + N_SUONI * SW, SY + j * SH), (200, 200, 200) if j % 4 == 0 else (110, 110, 110), 2 if j % 4 == 0 else 1)
    suonano = []
    for s_ in range(N_STEP):
        y = SY + (N_STEP - 1 - s_) * SH
        cv2.putText(im, str(s_ + 1), (8, y + 26), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (160, 160, 160), 1)
        for i in range(N_SUONI):
            if griglia[s_, i]:
                caldo = s_ == step
                colore = (40, 170, 255) if manuale[s_, i] else (60, 60, 220)     # arancio = mouse, rosso = camera
                cv2.circle(im, (SX + i * SW + SW // 2, y + SH // 2), 15 if caldo else 12, (255, 255, 255) if caldo else colore, -1)
                if caldo:
                    suonano.append(NOMI[i])
    for i, nome in enumerate(NOMI):
        cv2.putText(im, nome, (SX + i * SW + 3, SY + N_STEP * SH + 22), cv2.FONT_HERSHEY_SIMPLEX, 0.32, (255, 230, 150), 1)
    cv2.putText(im, "SUONA: " + (" + ".join(suonano) if suonano else "-"), (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.putText(im, f"{stato['bpm']} BPM   camera: {'ON' if stato['camera'] else 'OFF'}   {stato['avviso']}", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (170, 170, 170), 1)
    cv2.putText(im, "CLIC su una cella = accendi/spegni    X = svuota", (10, im.shape[0] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
    return im


# ---------------------------------------------------------------- sequencer
def sequencer(suoni):
    prossimo = time.perf_counter()
    while stato["attivo"]:
        step = stato["step"]
        for i in range(N_SUONI):
            if griglia[step, i]:
                suoni[i].play()
                if reg["on"]:
                    reg["eventi"].append((time.perf_counter() - reg["t0"], i))
        prossimo += 60 / stato["bpm"] / 4
        time.sleep(max(0, prossimo - time.perf_counter()))
        stato["step"] = (step + 1) % N_STEP


def click(evento, x, y, flags, param):
    if evento == cv2.EVENT_LBUTTONDOWN and len(angoli) < 4 and not stato["dito"]:
        angoli.append((x, y))


# ---------------------------------------------------------------- PRIVACY: volti
VOLTI_URL = "https://storage.googleapis.com/mediapipe-models/face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
PRIVACY = ["SPENTA", "VOLTI OSCURATI", "TUTTO SFOCATO"]
priv = {"modo": 1, "pronto": False, "det": None, "mp": None, "haar": None, "box": [], "persi": 99}


def carica_volti():
    """Prepara il riconoscimento dei volti. Se non riesce, passa a TUTTO SFOCATO."""
    priv["pronto"] = True
    try:
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision
        percorso = os.path.join(CARTELLA, "blaze_face_short_range.tflite")
        if not os.path.exists(percorso) or os.path.getsize(percorso) < 50000:
            print("Scarico il modello dei volti (solo la prima volta)...")
            subprocess.run(["curl", "-L", "-s", "-o", percorso, VOLTI_URL])
        if os.path.getsize(percorso) < 50000:
            raise RuntimeError("modello dei volti non scaricato")
        opz = vision.FaceDetectorOptions(base_options=BaseOptions(model_asset_path=percorso),
                                         running_mode=vision.RunningMode.VIDEO, min_detection_confidence=0.3)
        priv["det"], priv["mp"] = vision.FaceDetector.create_from_options(opz), mp
        return
    except Exception as e:
        print("Riconoscimento volti principale non disponibile (%s), provo quello di riserva." % e)
    try:
        h = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if h.empty():
            raise RuntimeError("file mancante")
        priv["haar"] = h
    except Exception:
        priv["modo"] = 2
        nota("Non riesco a riconoscere i volti: sfoco TUTTA l'immagine", 6)


def trova_volti(frame):
    if priv["det"] is not None:
        mp = priv["mp"]
        rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        ris = priv["det"].detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(time.perf_counter() * 1000))
        return [(d.bounding_box.origin_x, d.bounding_box.origin_y, d.bounding_box.width, d.bounding_box.height) for d in ris.detections]
    if priv["haar"] is not None:
        grigio = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return [tuple(map(int, b)) for b in priv["haar"].detectMultiScale(grigio, 1.1, 5, minSize=(60, 60))]
    return []


def oscura(vista, frame):
    """Applica la privacy all'immagine mostrata e registrata."""
    if priv["modo"] == 1 and not priv["pronto"]:
        carica_volti()
    if priv["modo"] == 2:
        h, w = vista.shape[:2]
        piccolo = cv2.resize(vista, (16, 9), interpolation=cv2.INTER_AREA)
        return (cv2.resize(piccolo, (w, h), interpolation=cv2.INTER_CUBIC) * 0.8).astype(np.uint8)
    if priv["modo"] == 1:
        trovati = trova_volti(frame)
        if trovati:
            priv["box"], priv["persi"] = trovati, 0
        else:
            priv["persi"] += 1           # volto perso per un attimo: continuo a coprire l'ultima zona
            if priv["persi"] > 45:
                priv["box"] = []
        H, W = vista.shape[:2]
        for (x, y, w, h) in priv["box"]:
            x0, y0 = max(0, int(x - w * 0.35)), max(0, int(y - h * 0.5))
            x1, y1 = min(W, int(x + w * 1.35)), min(H, int(y + h * 1.35))
            if x1 - x0 < 4 or y1 - y0 < 4:
                continue
            zona = cv2.resize(vista[y0:y1, x0:x1], (6, 6), interpolation=cv2.INTER_AREA)
            vista[y0:y1, x0:x1] = cv2.resize(zona, (x1 - x0, y1 - y0), interpolation=cv2.INTER_NEAREST)
    return vista


# ---------------------------------------------------------------- REGISTRAZIONE
FPS_REG = 30
reg = {"on": False, "vw": None, "t0": 0.0, "scritti": 0, "eventi": [], "nome": ""}


def trova_ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def reg_avvia(w, h):
    reg["nome"] = os.path.join(CARTELLA, time.strftime("groove_%Y%m%d_%H%M%S"))
    reg["vw"] = cv2.VideoWriter(reg["nome"] + "_muto.mp4", cv2.VideoWriter_fourcc(*"mp4v"), FPS_REG, (w, h))
    reg["eventi"], reg["scritti"], reg["t0"] = [], 0, time.perf_counter()
    reg["on"] = True
    nota("REGISTRAZIONE AVVIATA (SPAZIO per fermare)")


def reg_frame(img):
    """Scrive il fotogramma tante volte quante servono per restare a 30 al secondo."""
    da_scrivere = int((time.perf_counter() - reg["t0"]) * FPS_REG) - reg["scritti"]
    for _ in range(max(0, min(da_scrivere, 15))):
        reg["vw"].write(img)
        reg["scritti"] += 1


def reg_ferma():
    reg["on"] = False
    durata = reg["scritti"] / FPS_REG
    reg["vw"].release()
    audio = np.zeros(int(SR * (durata + 1)))
    for t, i in list(reg["eventi"]):
        a = int(t * SR)
        o = ONDE[i][:max(0, len(audio) - a)]
        audio[a:a + len(o)] += o
    audio = np.tanh(audio[:int(SR * durata)] * 0.9) * 0.85
    with wave.open(reg["nome"] + ".wav", "w") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((audio * 32767).astype(np.int16).tobytes())
    ff = trova_ffmpeg()
    finale = reg["nome"] + ".mp4"
    if ff:
        print("Unisco video e audio...")
        esito = subprocess.run([ff, "-y", "-loglevel", "error", "-i", reg["nome"] + "_muto.mp4", "-i", reg["nome"] + ".wav",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
                                "-shortest", finale])
        if esito.returncode == 0 and os.path.exists(finale):
            os.remove(reg["nome"] + "_muto.mp4")
            os.remove(reg["nome"] + ".wav")
            nota("VIDEO SALVATO: " + os.path.basename(finale), 8)
            return
    nota("Salvati video SENZA audio e audio separato. Per unirli: python3 -m pip install imageio-ffmpeg", 10)


def salva_groove():
    with open(os.path.join(CARTELLA, "groove.json"), "w") as f:
        json.dump({"bpm": stato["bpm"], "celle": [[int(a), int(b)] for a, b in zip(*np.nonzero(manuale))]}, f)
    nota("GROOVE SALVATO (L per ricaricarlo)")


def carica_groove():
    try:
        with open(os.path.join(CARTELLA, "groove.json")) as f:
            dati = json.load(f)
        manuale[:] = False
        for a, b in dati["celle"]:
            manuale[a, b] = True
        stato["bpm"] = int(dati.get("bpm", stato["bpm"]))
        nota("GROOVE CARICATO")
    except Exception:
        nota("Nessun groove salvato: prima premi S")


# ---------------------------------------------------------------- modo DITO
MODELLO_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
OSSA = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
        (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]
mano = {"mp": None, "det": None, "cur": None, "pizzico": False}


def carica_mano():
    """Prepara il riconoscimento della mano. Restituisce True se e' pronto."""
    if mano["det"] is not None:
        return True
    try:
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision
    except Exception as e:
        print("\n>>> Per il modo DITO manca una libreria. Premi Q, poi scrivi:\n"
              "    python3 -m pip install mediapipe\n    (errore: %s)\n" % e)
        return False
    percorso = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hand_landmarker.task")
    if not os.path.exists(percorso) or os.path.getsize(percorso) < 100000:
        print("Scarico il modello della mano (solo la prima volta)...")
        subprocess.run(["curl", "-L", "-s", "-o", percorso, MODELLO_URL])
    if not os.path.exists(percorso) or os.path.getsize(percorso) < 100000:
        print("\n>>> Non sono riuscito a scaricare il modello della mano. Controlla internet.\n")
        return False
    try:
        opz = vision.HandLandmarkerOptions(base_options=BaseOptions(model_asset_path=percorso),
                                           running_mode=vision.RunningMode.VIDEO, num_hands=1)
        mano["det"] = vision.HandLandmarker.create_from_options(opz)
        mano["mp"] = mp
    except Exception as e:
        print("\n>>> Il riconoscimento della mano non parte: %s\n" % e)
        return False
    return True


def trova_mano(frame):
    """Restituisce i 21 punti della mano in pixel (o None se non c'e')."""
    mp = mano["mp"]
    rgb = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    ris = mano["det"].detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(time.perf_counter() * 1000))
    if not ris.hand_landmarks:
        return None
    h, w = frame.shape[:2]
    return [(p.x * w, p.y * h) for p in ris.hand_landmarks[0]]


def passo_dito(vista, punti):
    """Griglia orizzontale (16 step x 8 suoni) su tutta l'immagine.
    Il cursore sta tra pollice e indice; pizzicando si mette o toglie un segnaposto."""
    h, w = vista.shape[:2]
    x0, y0 = 78, 48
    cw, ch = (w - x0 - 8) / N_STEP, (h - y0 - 8) / N_SUONI
    step = stato["step"]

    sopra = vista.copy()
    cv2.rectangle(sopra, (int(x0 + step * cw), y0), (int(x0 + (step + 1) * cw), int(y0 + N_SUONI * ch)), (255, 200, 90), -1)
    cv2.addWeighted(sopra, 0.4, vista, 0.6, 0, vista)
    for s_ in range(N_STEP + 1):
        x = int(x0 + s_ * cw)
        cv2.line(vista, (x, y0), (x, int(y0 + N_SUONI * ch)), (255, 255, 255), 2 if s_ % 4 == 0 else 1)
    for i in range(N_SUONI + 1):
        y = int(y0 + i * ch)
        cv2.line(vista, (x0, y), (int(x0 + N_STEP * cw), y), (255, 255, 255), 1)
    for i, nome in enumerate(NOMI):
        pos = (4, int(y0 + (i + 0.6) * ch))
        cv2.putText(vista, nome, pos, cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
        cv2.putText(vista, nome, pos, cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 230, 150), 1)
    for s_ in range(N_STEP):
        for i in range(N_SUONI):
            if manuale[s_, i]:
                c = (int(x0 + (s_ + 0.5) * cw), int(y0 + (i + 0.5) * ch))
                caldo = s_ == step
                cv2.circle(vista, c, int(min(cw, ch) * (0.42 if caldo else 0.34)), (255, 255, 255) if caldo else (40, 170, 255), -1)
                cv2.circle(vista, c, int(min(cw, ch) * 0.34), (0, 0, 0), 1)

    if punti is None:
        mano["cur"], mano["pizzico"] = None, False
        return
    pollice, indice = np.array(punti[4]), np.array(punti[8])
    grandezza = np.linalg.norm(np.array(punti[0]) - np.array(punti[9])) + 1e-6
    apertura = np.linalg.norm(pollice - indice) / grandezza
    centro = (pollice + indice) / 2
    mano["cur"] = centro if mano["cur"] is None else mano["cur"] * 0.5 + centro * 0.5
    cx, cy = mano["cur"]
    s_, i = int((cx - x0) // cw), int((cy - y0) // ch)
    dentro = 0 <= s_ < N_STEP and 0 <= i < N_SUONI
    if dentro:
        cv2.rectangle(vista, (int(x0 + s_ * cw), int(y0 + i * ch)), (int(x0 + (s_ + 1) * cw), int(y0 + (i + 1) * ch)), (0, 255, 255), 3)
    # pizzico con isteresi: scatta una volta sola quando le dita si chiudono
    if not mano["pizzico"] and apertura < 0.28:
        mano["pizzico"] = True
        if dentro:
            manuale[s_, i] ^= True
    elif mano["pizzico"] and apertura > 0.45:
        mano["pizzico"] = False
    for a, b in OSSA:
        cv2.line(vista, tuple(map(int, punti[a])), tuple(map(int, punti[b])), (255, 255, 255), 2)
    cv2.line(vista, tuple(map(int, pollice)), tuple(map(int, indice)), (0, 255, 255), 2)
    cv2.circle(vista, (int(cx), int(cy)), 12, (80, 255, 120) if mano["pizzico"] else (0, 255, 255), -1 if mano["pizzico"] else 3)


def click_schema(evento, x, y, flags, param):
    """Clic sul pannello Griglia: accende o spegne la cella."""
    if evento == cv2.EVENT_LBUTTONDOWN:
        i, r = (x - SX) // SW, (y - SY) // SH
        if 0 <= i < N_SUONI and 0 <= r < N_STEP:
            manuale[N_STEP - 1 - r, i] ^= True


def main():
    global griglia
    sorgente = sys.argv[1] if len(sys.argv) > 1 else "0"
    cam = cv2.VideoCapture(int(sorgente) if sorgente.isdigit() else sorgente)
    if not cam.isOpened():
        sys.exit("Non riesco ad aprire la camera: " + sorgente)

    pygame.mixer.init(SR, -16, 2, 256)
    pygame.mixer.set_num_channels(24)
    suoni = crea_suoni()
    threading.Thread(target=sequencer, args=(suoni,), daemon=True).start()

    cv2.namedWindow("Camera")
    cv2.setMouseCallback("Camera", click)
    cv2.moveWindow("Camera", 0, 0)
    cv2.namedWindow("Griglia")
    cv2.setMouseCallback("Griglia", click_schema)
    cv2.moveWindow("Griglia", 910, 0)
    rilevate = np.zeros((N_STEP, N_SUONI), dtype=bool)
    vuoto = None
    conta = np.zeros((N_STEP, N_SUONI), dtype=np.int8)
    spostata = False
    ANGOLI = ["VICINO a SINISTRA", "VICINO a DESTRA", "LONTANO a DESTRA", "LONTANO a SINISTRA"]

    while True:
        ok, frame = cam.read()
        if not ok:
            break
        frame = cv2.resize(frame, (900, int(frame.shape[0] * 900 / frame.shape[1]) // 2 * 2))
        if stato["dito"]:
            frame = cv2.flip(frame, 1)                     # effetto specchio
        vista = oscura(frame.copy(), frame)
        if not stato["dito"]:
            for p in angoli:
                cv2.circle(vista, p, 6, (0, 255, 0), -1)
        if stato["dito"]:
            passo_dito(vista, trova_mano(frame))
            msg = "MODO DITO: pizzica = metti/togli | SPAZIO = registra"
        elif len(angoli) == 4:
            g = raddrizza(frame, angoli)
            if vuoto is not None:
                # una cella cambia stato solo se resta uguale per alcuni fotogrammi di fila
                conta = np.clip(conta + np.where(rileva(g, vuoto, stato["soglia"]), 1, -1), 0, 5).astype(np.int8)
                rilevate = np.where(conta >= 4, True, np.where(conta <= 1, False, rilevate))
            disegna_griglia(vista, angoli)
            msg = "Premi V con la griglia VUOTA" if vuoto is None else "Appoggia gli oggetti (R = rifai angoli, Q = esci)"
        else:
            msg = f"D = modo dito | oggetti: clic {len(angoli) + 1}/4 {ANGOLI[len(angoli)]}"
        # se quasi tutta la griglia risulta piena, l'inquadratura e' cambiata: la camera viene ignorata
        troppe = rilevate.sum() > N_STEP * N_SUONI * 0.3
        stato["avviso"] = "privacy: " + PRIVACY[priv["modo"]] + ("" if not troppe or stato["dito"] else " | premi V")
        griglia = manuale | rilevate if (stato["camera"] and not troppe and not stato["dito"]) else manuale.copy()
        cv2.imshow("Griglia", schema())
        if reg["on"]:
            reg_frame(vista)                               # si registra l'immagine pulita, senza le scritte gialle
            sec = int(time.perf_counter() - reg["t0"])
            cv2.circle(vista, (vista.shape[1] - 110, 24), 9, (0, 0, 255), -1)
            cv2.putText(vista, "REC %02d:%02d" % (sec // 60, sec % 60), (vista.shape[1] - 95, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        if time.time() < stato["nota_fino"]:
            msg = stato["nota"]
        cv2.putText(vista, msg, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 5)
        cv2.putText(vista, msg, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
        cv2.imshow("Camera", vista)

        k = cv2.waitKey(1) & 0xFF
        if ord("A") <= k <= ord("Z"):
            k += 32                          # funziona anche con il Blocco Maiuscole
        if k == ord("q"):
            break
        elif k == ord(" "):
            if reg["on"]:
                reg_ferma()
            else:
                reg_avvia(vista.shape[1], vista.shape[0])
        elif k == ord("p"):
            priv["modo"] = (priv["modo"] + 1) % 3
            nota("PRIVACY: " + PRIVACY[priv["modo"]])
        elif k == ord("s"):
            salva_groove()
        elif k == ord("l"):
            carica_groove()
        elif k == ord("v") and len(angoli) == 4:
            vuoto = raddrizza(frame, angoli)
            conta[:] = 0
        elif k == ord("r"):
            angoli.clear()
            vuoto = None
            conta[:] = 0
            rilevate[:] = False
        elif k == ord("d"):
            if stato["dito"]:
                stato["dito"] = False
            elif carica_mano():
                stato["dito"] = True
            else:
                print(">>> Modo dito non disponibile: leggi il messaggio qui sopra.")
        elif k == ord("x"):
            manuale[:] = False
        elif k == ord("c"):
            stato["camera"] = not stato["camera"]
        elif k in (ord("+"), ord("=")):
            stato["bpm"] = min(200, stato["bpm"] + 5)
        elif k == ord("-"):
            stato["bpm"] = max(60, stato["bpm"] - 5)
        elif k == ord("]"):
            stato["soglia"] += 3
        elif k == ord("["):
            stato["soglia"] = max(5, stato["soglia"] - 3)

    if reg["on"]:
        reg_ferma()
    stato["attivo"] = False
    cam.release()
    cv2.destroyAllWindows()
    pygame.mixer.quit()


if __name__ == "__main__":
    main()
