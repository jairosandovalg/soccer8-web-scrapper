import time
import requests
import sys
import subprocess
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

# --- CONFIGURACIÓN DE TELEGRAM ---
TELEGRAM_TOKEN = "8923959866:AAES1dc4LAsedUKUsGR4p5D1SkaMt7nKyes"
CHAT_ID = "7272170952"
def enviar_alerta_telegram(mensaje):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": mensaje,
        "parse_mode": "Markdown"
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Error al enviar mensaje a Telegram: {e}")

# --- INSTALACIÓN DE PLAYWRIGHT (AUTOMÁTICA) ---
def asegurar_playwright():
    try:
        subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
    except:
        pass

asegurar_playwright()

# --- FUNCIÓN DE EXTRACCIÓN (Tu misma lógica optimizada) ---
def extraer_estadisticas_partido(playwright_context, url_partido):
    datos_partido = {
        "Marcador": "- - -",
        "Cuotas": "- - -",
        "Tiempo/Estado": "-",
        "Minuto": "-",
        "Stats": {}
    }
    page = None
    try:
        page = playwright_context.new_page()
        page.goto(url_partido, timeout=25000, wait_until="domcontentloaded")
        page.wait_for_selector("div.detailScore__wrapper", timeout=10000)
        
        try:
            page.wait_for_selector("button[data-analytics-bookmaker-id='660']", timeout=5000)
            page.wait_for_timeout(1500)
        except: pass 

        soup = BeautifulSoup(page.content(), "html.parser")
        
        score = soup.select_one("div.detailScore__wrapper")
        if score: datos_partido["Marcador"] = score.get_text(strip=True)
        
        status = soup.select_one("span.fixedHeaderDuel__detailStatus")
        if status: datos_partido["Tiempo/Estado"] = status.get_text(strip=True)
        
        minuto = soup.select_one("span.eventTime")
        if minuto: datos_partido["Minuto"] = minuto.get_text(strip=True)

        botones = soup.find_all("button", {"data-analytics-bookmaker-id": "660"})
        valores = []
        for btn in botones:
            span = btn.find("span", {"data-testid": "wcl-oddsValue"})
            if span: valores.append(span.get_text(strip=True))
        
        if len(valores) >= 3:
            datos_partido["Cuotas"] = f"1:{valores[0]} X:{valores[1]} 2:{valores[2]}"

        selector_boton = "//button[@role='tab' and contains(., 'Estadísticas')]"
        if page.locator(selector_boton).count() > 0:
            page.locator(selector_boton).first.click(force=True)
            page.wait_for_timeout(1000)
            soup_s = BeautifulSoup(page.content(), "html.parser")
            for fila in soup_s.find_all("div", {"data-testid": "wcl-statistics"}):
                cat = fila.find("div", {"data-testid": "wcl-statistics-category"})
                if cat:
                    h = fila.find("div", class_=lambda x: x and 'wcl-homeValue' in x)
                    v = fila.find("div", class_=lambda x: x and 'wcl-awayValue' in x)
                    datos_partido["Stats"][f"{cat.get_text(strip=True)} (L)"] = h.get_text(strip=True) if h else "0"
                    datos_partido["Stats"][f"{cat.get_text(strip=True)} (V)"] = v.get_text(strip=True) if v else "0"
    except: pass
    finally:
        if page: page.close()
    return datos_partido

# --- BUCLE PRINCIPAL 24/7 ---
def iniciar_monitor():
    enviar_alerta_telegram("🤖 *Bot de Flashscore iniciado correctamente y operando 24/7*.")
    
    # Memoria temporal para evitar repetir alertas idénticas del mismo partido en el mismo minuto
    partidos_notificados = set()

    while True:
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
                context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
                main = context.new_page()
                
                main.goto("https://www.flashscore.pe/", timeout=60000)
                btn_live = "//div[contains(@class, 'filters__text') and text()='EN DIRECTO']"
                main.wait_for_selector(btn_live, timeout=15000)
                main.locator(btn_live).click()
                main.wait_for_timeout(3000)
                
                soup = BeautifulSoup(main.content(), "html.parser")
                partidos = soup.find_all("div", id=lambda x: x and x.startswith("g_1_"))
                
                for p_div in partidos[:10]: # Monitorear los primeros 10 en vivo
                    id_p = p_div.get('id').split('_')[-1]
                    h_team = p_div.find("div", class_=lambda c: c and "home" in c.lower() and "participant" in c.lower())
                    a_team = p_div.find("div", class_=lambda c: c and "away" in c.lower() and "participant" in c.lower())
                    nombre_partido = f"{h_team.get_text(strip=True) if h_team else 'Local'} vs {a_team.get_text(strip=True) if a_team else 'Visitante'}"
                    
                    url = f"https://www.flashscore.pe/partido/{id_p}/#/resumen/estadisticas"
                    data = extraer_estadisticas_partido(context, url)
                    
                    # EJEMPLO DE CONDICIÓN DE ALARMA: 
                    # Si el partido está avanzado (ej. Minuto 70 en adelante) y cumple alguna regla analítica
                    minuto_txt = data["Minuto"]
                    
                    # Clave única para control de spam de alertas
                    clave_alerta = f"{id_p}_{data['Marcador']}_{minuto_txt}"
                    
                    if clave_alerta not in partidos_notificados and data["Marcador"] != "- - -":
                        # Aquí puedes filtrar u ordenar qué enviar. 
                        # Enviemos un reporte de prueba o condición específica:
                        mensaje = (
                            f"⚽ *Actualización Partido*\n"
                            f"📌 *{nombre_partido}*\n"
                            f"📊 Marcador: `{data['Marcador']}`\n"
                            f"⏱️ Tiempo: {data['Tiempo/Estado']} ({minuto_txt})\n"
                            f"💰 Cuotas: `{data['Cuotas']}`"
                        )
                        enviar_alerta_telegram(mensaje)
                        partidos_notificados.add(clave_alerta)
                        
                        # Limitar tamaño del set de memoria para evitar saturación de RAM
                        if len(partidos_notificados) > 200:
                            partidos_notificados.clear()

                browser.close()
        except Exception as e:
            print(f"Error en ciclo general: {e}")
        
        # Esperar 2 minutos antes del próximo escaneo masivo para no saturar la web ni banear la IP
        time.sleep(120)

if __name__ == "__main__":
    iniciar_monitor()
