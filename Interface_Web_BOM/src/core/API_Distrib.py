"""Outil Requête API : interroge les distributeurs (DigiKey, Mouser, Farnell/element14, Future Electronics).

Fonctions d'interrogation (un composant ou une recherche par mots-clés) :
    query_digikey, query_mouser, query_element14 (et sa version
    `query_element14_rate_limited`), query_future_electronics.
    -> Chacune retourne le même format de réponse (voir ci-dessous).
Recherche d'équivalents DigiKey :
    query_digikey_sub
    -> Outil de substitution DigiKey (Cross-Reference), géré par DigiKey.
Utilitaires :
    get_digikey_token (jeton OAuth2 DigiKey), info_MSL (niveau de sensibilité à
    l'humidité), creer_session_resiliente (session HTTP avec réessais),
    normalize_status (statut de cycle de vie normalisé).

Format commun des réponses `query_*` :
    {"offres": [ {"REF", "fabricant", "datasheet", "status", "Description",
                  "Rohs", "Reach", "boitier", "Dimensions", "Temp_fonc",
                  "Temp_stock", "humidity", "Floor_life",
                  "Package": [ {"Distributeur", "Conditionnement",
                                "Stock_Disponible", "MOQ",
                                "Prix": [ {"Quantite", "Prix_Unitaire"} ]} ]} ],
     "alternatives": [str], ...}
    ou {"Erreur": message} en cas d'échec.
Les clés spécifiques à un distributeur (CategoryID, Parameters, PN pour DigiKey ;
Descriptions pour Mouser et Farnell ; Parameters pour Farnell) sont décrites
dans chaque fonction.

Clés d'API lues dans l'environnement : DIGIKEY_CLIENT_ID, DIGIKEY_CLIENT_SECRET,
MOUSER_API_KEY, FARNELL_API_KEY, FUTURE_ELECTRONICS_KEY.
"""
#Librairies
import requests
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter
import logging
import urllib.parse
import os 
import time
import threading
from src.core.manufacturers import are_same_manufacturer
logger = logging.getLogger(__name__)
# Niveaux de sensibilité à l'humidité (MSL) : durée de vie hors sachet, stockage et humidité.
Dico_MSL ={
  "MSL 1": {
    "Floor Life": "Illimité",
    "stockage" : "≤30°C",
    "humidite" : "≤ 85% RH",
    "Dry Pack Required": "No"
  },
  "MSL 2": {
    "Floor Life": "1 an",
    "stockage" : "≤30°C",
    "humidite" : "≤ 60% RH",
    "Dry Pack Required": "Yes"
  },
  "MSL 2a": {
    "Floor Life": "4 semaines",
    "stockage" : "≤30°C",
    "humidite" : "≤ 60% RH",
    "Dry Pack Required": "Yes"
  },
  "MSL 3": {
    "Floor Life": "168 heures (7 jours)",
    "stockage" : "≤30°C",
    "humidite" : "≤ 60% RH",
    "Dry Pack Required": "Yes"
  },
  "MSL 4": {
    "Floor Life": "72 heures (3 jours)",
    "stockage" : "≤30°C",
    "humidite" : "≤ 60% RH",
    "Dry Pack Required": "Yes"
  },
  "MSL 5": {
    "Floor Life": "48 heures (2 jours)",
    "stockage" : "≤30°C",
    "humidite" : "≤ 60% RH",
    "Dry Pack Required": "Yes"
  },
  "MSL 5a": {
    "Floor Life": "24 heures (1 jours)",
    "stockage" : "≤30°C",
    "humidite" : "≤ 60% RH",
    "Dry Pack Required": "Yes"
  },
  "MSL 6": {
    "Floor Life": "étuvage obligatoire",
    "stockage" : "",
    "humidite" : "",
    "Conditions": "Time on Label (TOL)",
    "Dry Pack Required": "Yes"
  }
}
# Noms de fabricants reconnus par Mouser (recherche par référence et fabricant).
Dico_Mouser = ["1BitSquared","1Global","2J Antennas","3M","4D Systems","AAEON","AATC","Aavid","ABB","ABLIC","ABRACON","Accelerated Tech","Acconeer","ACEINNA","Aces Electronics","AcSiP","Adafruit","Adam Tech","ADDA","ADLINK Technology","Advanced Energy","Advanced Illumination","Advanced Linear Devices","Advanced Photonix","Advanced Thermal Solutions","Advantech","AEM","Aerio Solutions","AIM Solder","AirBorn","Airgain","Alif Semiconductor","Allegro MicroSystems","Alliance Memory","Alorium Technology","Alpha (Taiwan)","Alpha Wire","Alps Alpine","Altech","Altera","Altran Magnetics","Alt Shift","Ambiq","AMD","American Bright LED","AMobile Solutions","Amphenol","Ampleon","AMPROBE","AMSECO","ams OSRAM","Amulet Technologies","Analog Devices Inc.","ANAVI Technology","Anderson Power Products","Andes Technology","Andy Haas","Antenova","Apacer","APC-E","Apem","Apex Microtechnology","Apex Tool Group","apf.audio","AP Memory Technology","APM HEXSEAL","Apogee Semiconductor","Applied Motion","Aptiv","Aratas","ARBOR Technology","Architeuthis Flux","Arduino","ArduSimple","Aries Electronics","Asahi Kasei Microdevices","Astera Labs","Astrocast","Astrodyne TDI","Asus","ATC Diversified Electronics","ATI Industrial Automation","ATLAS","Atmosic Technologies","Atollic Inc.","ATOP","ATP Electronics","Auer Signal","Auvidea","Avalanche Technology","Aven","Avery Dennison","Axelera AI","Axiometa","Axiomtek","Azoteq","B&K Precision","Banner Engineering","Basler","BCM Advanced Research","BeagleBoard","BECOM","Bel","Bela","Belden Wire & Cable","Bellin Dynamic Systems","Bel Power Solutions","Benewake","Bergquist Company","BIAS Power","Bitmerse","BIVAR","BJB Electric","Blackhawk","BlackIoT","BOPLA","Boreas Technologies","Bosch","Bourns","Brainboxes","Breadstick Innovations","Bridgetek","Broadcom Limited","Bud Industries","Bulgin","BusBoard Prototype Systems","C&K Aerospace","C&K Switches","Caddock","Calex","Calian","Cal Test Electronics","Caplugs","Carclo","Cardona Bits","Carling Technologies","Carlo Gavazzi","CCS","CEL","Central Semiconductor","Ceva","Chemi-Con","Chemtronics","CHERRY","CHERRY Embedded Solutions","Chip Quik","Cicor","Cinch Connectivity Solutions","Cincon","Cirque","Cirrus Logic","Citel","Citizen","CMG Research","CML Micro","Coherent","Coilcraft","Comchip Technology","Conexio Technologies","congatec","Connected Development","Connective Peripherals","ControlByWeb","Coral","Cornell Dubilier / Knowles","Corning","Cosel","Coto Technology","Cree LED","Critical Link","Crouzet","Crowd Supply","Crystek","CSB","CTS","CUI Inc.","cupl","CW Industries","Cyntec","Dailywell","Daniels Manufacturing","DAQiFi","Davies Molding","DB Unlimited","DeepSea Developments","Deepwave Digital","Delevan","Delta Electronics","Delta Electronics Mfg Corp","Deltron","Desco","Desco Tools","Design Gateway","DFRobot","Dialight","DiceKeys","Digi International","Digilent","Digital View","Diode Laser Concepts","Diodes Delight","Diodes Incorporated","DIOO","Diotec Semiconductor","Diptronics","Displaytech","Display Visions","dissecto","DiTom","DLP Design","Doodle Labs","DPTechnics","Dunbar","Duracell","Dynament","Eagle Plastic Devices","EAO","Eaton","ebm-papst","eCOUNT Embedded","ECS","EDAC","EDATEC","EETools","Elecrow","Electroswitch","elektroThing","ELKO EP","Elprotronic Inc.","Embedded Artists","EMO Systems","Endress+Hauser","EnOcean","Envox Experimental Zone","EPC","EPC Space","e-peas","Epson","ERP Power","Espressif","Essentra","ESS Technology","E-Switch","E-T-A Circuit Breakers","ETA-USA","ETI Systems","Eurolan","Eurotech","Evans Group","Everlight","Everspin Technologies","Evezor","Exascend","Excamera Labs","Excelitas","Extech","EyeCloud","EZ32","Ezurio","Fair-Rite","Fairview Microwave","Fanstel","Fascomp","Fastron","FCL Components","Festo","Fingerprints","Finwave Semiconductor","Fischer Connectors","Flambeau","Flex","Fluke","Foosn","Formerica","Fortebit","FRAMOS","FTDI","Futaba","Future Designs, Inc. (FDI)","GCT","GHI Electronics","GigaDevice","GIGAIPC","Glenair","Globalscale Technologies","Global Specialties","Gore","GOWIN Semiconductor","Grayhill","Great Big Factory","Great Scott Gadgets","Greenliant","Grinn","GSI Technology","Guerrilla RF","Hackboard","HackerGadgets","Hailo","HALO Electronics","Halo Microelectronics","Hammond","Hantronix","HARTING","Harwin","Hatch Lighting","HDP Power","HellermannTyton","Hencke Technologies","Heyco","Hilscher","Hirose Electric","Hirschmann","HMS Networks","Honeywell","HUBER+SUHNER","Hurley Research","HW Media Lab","Hyfix","IAR Systems","ICE Components","iC-Haus","icotek","Icy Electronics","iDEAL Semiconductor","IDEC","IEI","IET Labs","iFixit","Ignion","igus","indie Semiconductor","Industrial Shields","Industruino","Infineon","InnoComm","Innodisk","InnoPhase IoT","Innovative Sensor Technology","Inolux","InPlay","iNRCORE","Insight SiP","Inspired LED","Intel","Intelligenate","Intelligent Memory","InterFET","International Power","Inventek Systems","Inventus Power","Io Audio","IoTeX","IoTize","Ioxus","IQD Frequency Products","Iso-Tip","ISSI","I-SYST","ITT Cannon","ITW Switches","iVativ","iWave Global","IXYS","JAE Electronics","JKL Components","Johanson","Johnson Electric","Jonard Tools","Jorjin","JST","JUMO","Kaga FEI","Kamaya","Ka-Ro electronics","Keithley Instruments, Inc.","KEMET","Kester","Keysight","Keystone Electronics","Kinetic Technologies","Kingbright","Kingston","Kioxia","Klein Tools","Kneron","Knowles","KOA Speer","Kobiconn","Kontron","KOSTAL","KrakenRF","krtkl","KS Terminals","KUNBUS","Kycon","KYOCERA","KYOCERA AVX","Labforge","Laird","Laird Technologies","Lambda Nu","Lantronix","LAPP","Lattice","L-Com","LeaderTech","Ledil","LedLink Optics","leetronics","Lelon","LEM","LEMO","Leopard Imaging","LightWare","Lime","Linear Integrated Systems","Liquid Instruments","LITEON","LITEON Power","Littelfuse","Lixie Labs","Loctite","Lorlin","LPRS","Lumberg Automation","Lumex","Lumileds","Luminus Devices","Lumissil","LUTZE","Luxonis","M5Stack","MACOM","Macronix","MadMachine Limited","MakerBot","MakerQueenAU","Mallory Sonalert","Maple Systems","Marki Microwave","Marktech Optoelectronics","Marquardt","Marvell","Masach Tech","Matrix Industries","Matrix Orbital","Maxlab","MaxLinear","Maxtena","Maxwell Technologies","MDC","MEAN WELL","MeatPi","MediaTek","meerecompany","Melexis","MemryX","MEMSIC","Menda","Menlo Micro","Merit Sensor","Mersen","Metcal","METZ CONNECT","MG Chemicals","MH Connectors","Micrium","microbit","MicroCare","Microchip","Micro Commercial Components (MCC)","Micro Crystal","Micro-Mode","Micron Technology","MicroPhase","MicroPhonon","MicroStrain by HBK","Microtherm Sentronic","Microtips Technology","MicroWave Technology","Mide","Mikroe","Mill-Max","MIL Tools","Minebea","Mini-Circuits","Mitsubishi Electric","Mitsumi","Mixtile Limited","MNT Research","Mobix Labs","Molex","Monnit","MonoDAQ","Monolithic Power Systems (MPS)","Mord Innovations","Morpheans","Morse Micro","Mountain Switch","Move-X","Mpression","MSA Safety","MSL","Mueller Electric","MultiTech","Murata","Murrelektronik","Murrplastik","MYIR","Nanopower Semiconductor","Navitas Semiconductor","NDK","NeoCortec","Nessie Circuits","NetBurner","NetPower Technologies","Networked Artifacts","Neuralaxy","Neutrik","NewAE Technology","New Age Enclosures","New Energy","Newhaven Display","Nexcom","Nexperia","Nichicon","Nidec","Nisshinbo Micro Devices","Niterra","NKK Switches","NMB Technologies","noliLab","NorComp","Nordic Semiconductor","Noritake","Northern Technologies","NOSHOK","Nth Dimension","Nuvoton","NXP","Octavo Systems","Oddly Specific Objects","ODrive Robotics","ODU","Ohmic Limited","Ohmite","Olimex Ltd.","Olmatic","OLogic","OmniOn Power","OmniPreSense","Omron","OncQue","Onion","onsemi","Opto 22","ORing","Orion Fans","OSEPP Electronics","Othernet","OTTO","Overview Ltd.","PacTec","Panasonic","Panavise","Panduit","Panjit","Parallax","Parker Chomerics","Particle","Pasternack","PCB Arts","PCTEL","PEM","Penguin Edge","Performance Motion Devices","Pervasive Displays","Phambili","Phihong","Phoenix Contact","Pico Technology","Pimoroni","Ping Hobbyelektronik","Pipo Interfaces","Pixblasters","Plato","Pletronics","PolyPhaser","Pomona","Ponoor Experiments","Positronic","Powercast","PowerFilm","Power Integrations","Power-Sonic","Preci-dip","ProGrAnalog Corp","Prokyber","ProSoft Technology","Protektive Pak","Proterial","ProtoCentral","Pro-Wave Electronics","pSemi","PUI Audio","Pulse","Qoitech","Qorvo","Qualcomm RF360","Qualtek","Quectel","QuickLogic","Radiall","Radiona","RAF Electronic Hardware","RAFI","RAMXEED","Raspberry Pi","RECOM","Rectron","Red Pitaya","ReFLEX CES","Rego Electronics","RELOC","Renaissance","Renata","Renesas Electronics","Reversec","RFbeam","RFMi","RF Solutions","Richtek","Riverdi","RK Rose+Krieger","Robins Tools","ROBOTIS","ROHM Semiconductor","RoomSense Labs","Rose","Rosenberger","Royalohm","RRC Power Solutions","RT-Thread","Rubycon","Saleae","Same Sky","Samsung Electro-Mechanics","Samtec","Sanan Semiconductor","SanDisk","SanRex","Sanyo Denki","SaraAI","Sargent Tools","Schaltbau","SchmartBoard","Schneider Electric","Schurter","Schweitzer Engineering Laboratories, Inc.","ScioSense","SCS","SECO","Securing Hardware","Seeed Studio","Segger Microcontroller","Seiko Instruments","SEI Stackpole","SemiQ","Semitec","Semtech","Sensata","Senseair","Sensepeek","SensePlex","SensiEDGE","Sensirion","Sensore Electronic","Sequans","Sequent Microsystems","SERPAC","Servometer","Sfera Labs","Sharp Microelectronics","Sherex","Shibaura Electronics","Shin Chin","Shindengen","SI","Siemens","SiFive","Signalens","Signaloid","Signetik","Signoid","Silanna","Silergy","Silex Technology","Silicognition","Silicom","Silicon Labs","Silvertel","SiMa","Simpson","Siretta","SiTime","Sitron Labs","SkyHigh Memory","Skyworks","SMART","Smart Bee Designs","SMART Modular Technologies","Smiths Interconnect","SolaHD","Soldered","Solidigm","SoMLabs","Song Chuan","Sonocotta","Sony","Soracom","Souriau","SparkFun Electronics","Spectra Symbol","Spectrum Control","SpotSee","SQFMI","SST Sensing","Staco","Standex Electronics","Stanley Electric","Starcat","StarTech","STEMinds","StereoLabs","STMicroelectronics","Storm Interface","Sumida","Summa Cogni","Sunbank","Sundance DSP","Sunon","Superior Sensor Technology","Sure-Seal","Susumu","Sutajio Kosagi","Swissbit","Switchcraft","Swivellink","Synaptics","Syntiant","Tadiran Batteries","Taica","Taiwan Semiconductor","TAIYO YUDEN","Tall Dog Electronics","Tamura","Taoglas","Tark Thermal Solutions","TDK","TDK-Lambda","TechNexion","Technology Automation Consulting","Techspray","Techway","TechxArtisan","TE Connectivity","TE Connectivity Divested","Tekscan","TEKTELIC","Tektronix","Teledatics","Teledyne FLIR","Teledyne LeCroy","Teledyne Relays","Telemecanique Sensors","Telink","Telit Cinterion","Teltonika","Tempo Semiconductor","Terabee","Terasic","Texas Instruments","THAT Corporation","Tianma","Tinkerforge","TinkeringTech","TinyCircuits","tinyVision.ai","Togglebit","Toradex","Torex Semiconductor","Toshiba","TRACO Power","Transtector","Trenz Electronic","Triad Magnetics","Tripp Lite","Tri-Star Electronics","Trumeter","TT Electronics","TTI, Inc Assembly","TTM Technologies","Tusonix / CTS","Twin Industries","TXC Corporation","u-blox","Uhome","Ultralife","Unexpected Maker","Unspecified","Upside Down Labs","Vacuumschmelze","Varitronix","VCC","Vector","Versarien","Vertiq","VIA Technologies","Vicharak","Vicor","Virtium","Visaton","Vishay","Vishay Precision Group","Vision Components","Vision Engineering","Volex","VORAGO Technologies","VOX Power","WAGO","Wakefield Thermal","Walsin","Wandboard","Wavelet Lab","Wee Noise Makers","WeEn Semiconductors","Weidmuller","Weintek","Well Buying","Western Design Center (WDC)","White-Rodgers","Wiha","WIMA","Winbond","Winchester Interconnect","Wiremold","WIZnet","Wolfspeed","Wurth Elektronik","Xeltek","Xenarc","Xicon","X-Microwave","XMOS","XP Power","Xsens","Xtech","Xvisio","YAGEO","YAGEO Nexensos","Yamaichi Electronics","Yazaki","Zentel Japan","ZF Electronics","ZiLOG","Zipcores"]

# Limitation de débit Farnell : un appel au plus toutes les DELAI_MIN_FARNELL secondes.
farnell_lock = threading.Lock()
dernier_appel_farnell = 0.0
DELAI_MIN_FARNELL = 1

def info_MSL(msl):
    """Retourne les conditions de manipulation associées à un niveau MSL.

    Le niveau MSL (Moisture Sensitivity Level) est recherché dans le texte fourni
    puis traduit à l'aide de `Dico_MSL`.

    Parameters
    ----------
    msl : str
        Niveau de sensibilité à l'humidité tel que renvoyé par le distributeur (ex. "MSL 3").

    Returns
    -------
    dict
        Clés "Floor Life", "stockage", "humidite", "Dry Pack Required" (et
        "Conditions" pour MSL 6) ; dictionnaire vide si le niveau est inconnu.
    """

    if "1" in msl :
        return Dico_MSL["MSL 1"]
    if " 2" in msl :
        return Dico_MSL["MSL 2"]
    if "2a" in msl :
        return Dico_MSL["MSL 2a"]
    if "3" in msl :
        return Dico_MSL["MSL 3"]
    if "4" in msl :
        return Dico_MSL["MSL 4"]
    if " 5" in msl :
        return Dico_MSL["MSL 5"]
    if "5a" in msl :
        return Dico_MSL["MSL 5a"]
    if "6" in msl :
        return Dico_MSL["MSL 6"]
    else:
        return {}

def creer_session_resiliente():
    """Crée une session HTTP configurée pour réessayer automatiquement en cas d'échec.

    Stratégie de réessai : 3 tentatives au maximum, délai exponentiel (facteur 2,
    plafonné à 5 s) sur les codes HTTP 500, 502, 503 et 504, pour les méthodes HEAD,
    GET, OPTIONS et POST. Le `Retry-After` du serveur n'est pas pris en compte.

    Returns
    -------
    requests.Session
        Session dont les adaptateurs http:// et https:// appliquent cette stratégie.
    """
    session = requests.Session()
    
    # Configuration de la stratégie de Retry
    strategie = Retry(
        total=3,                # Nombre maximum de tentatives
        backoff_factor=2,  
        backoff_max=5,    
        status_forcelist=[500, 502, 503, 504], # Codes HTTP déclenchant la nouvelle tentative
        allowed_methods=["HEAD", "GET", "OPTIONS", "POST"],
        raise_on_status=False,
        respect_retry_after_header=False
    )
    
    # Application de la stratégie à la session
    adaptateur = HTTPAdapter(max_retries=strategie)
    session.mount("https://", adaptateur)
    session.mount("http://", adaptateur)
    
    return session

# Sessions HTTP globales (une par distributeur) avec réessais automatiques
session_dk = creer_session_resiliente()
session_ms = creer_session_resiliente()
session_fn = creer_session_resiliente()
session_fe = creer_session_resiliente()
session_tme = creer_session_resiliente()

def get_digikey_token():
    """Récupère un jeton d'accès OAuth2 (client_credentials) auprès de DigiKey.

    Les identifiants sont lus dans les variables d'environnement
    `DIGIKEY_CLIENT_ID` et `DIGIKEY_CLIENT_SECRET`.

    Returns
    -------
    str | None
        Jeton d'accès, ou None en cas d'erreur réseau ou de réponse sans jeton.
    """
    url = "https://api.digikey.com/v1/oauth2/token"
    DIGIKEY_CLIENT_ID= os.getenv("DIGIKEY_CLIENT_ID")
    DIGIKEY_CLIENT_SECRET= os.getenv("DIGIKEY_CLIENT_SECRET")
    payload = {
        "client_id": DIGIKEY_CLIENT_ID,
        "client_secret": DIGIKEY_CLIENT_SECRET,
        "grant_type": "client_credentials"
    }
    response = None
  
    try:
        
        response = requests.post(url, data=payload)
        
        token_data = response.json()
        return token_data.get("access_token")
    except requests.exceptions.RequestException as e:
        logger.info(f"Erreur lors de la récupération du token : {e}")
        if response is not None:
            logger.info("Détails :", response.text)
        return None

#API DIGIKEY
def query_digikey(mpn,token_digykey,Actif,Rohs,Type_Research,extras=None):
    """Interroge l'API DigiKey (recherche par mots-clés, jusqu'à 5 produits).

    Locale FR, devise EUR. Les produits renvoyés sont transformés dans le format
    commun du module (une offre par produit, un conditionnement par variation).

    Parameters
    ----------
    mpn : str
        Référence recherchée, éventuellement suivie du nom du fabricant ("MPN
        Fabricant"). Le premier mot est la référence.
    token_digykey : str | None
        Jeton d'accès (cf. `get_digikey_token`).
    Actif : bool
        Si True, ne retient que les produits actifs.
    Rohs : bool
        Si True, ne retient que les produits conformes RoHS.
    Type_Research : bool
        True : recherche par mots-clés, sans contrôle de la référence ;
        False : seuls les produits dont la référence commence par le premier mot de
        `mpn` sont conservés.
    extras : dict | None
        Filtres de recherche paramétrique (catégorie et paramètres) ajoutés à la requête.

    Returns
    -------
    dict
        En cas de succès : {"offres": [...], "alternatives": [], "CategoryID": ...,
        "Parameters": [...], "PN": ...} où `CategoryID` identifie la catégorie
        DigiKey, `Parameters` les filtres de paramètres du produit
        ({"ParameterId", "FilterValues"}) et `PN` la première référence DigiKey ;
        sinon {"Erreur": message}.
    """
    url = "https://api.digikey.com/products/v4/search/keyword"
    if token_digykey == None : return {"Erreur" : "Token API échoué OU Erreur réseau"}
    DIGIKEY_CLIENT_ID= os.getenv("DIGIKEY_CLIENT_ID")
    headers = {
        "Authorization": f"Bearer {token_digykey}",
        "X-DIGIKEY-Client-Id": DIGIKEY_CLIENT_ID,
        "X-DIGIKEY-Locale-Site": "FR", 
        "X-DIGIKEY-Locale-Language": "fr", 
        "X-DIGIKEY-Locale-Currency": "EUR",
        "Content-Type": "application/json"
    }
    keywords = mpn.split()
    payload = {
        "Keywords": mpn,
        "Limit" : 5, 
        "FilterOptionsRequest":{"SearchOptions":[]}
    }
    if extras:
        payload["FilterOptionsRequest"]["ParameterFilterRequest"] = extras

    if Actif :
        payload["FilterOptionsRequest"]["StatusFilter"] = [{"Id":"0"}]
        # payload["FilterOptionsRequest"]["SearchOptions"].append("InStock")
    if Rohs :
        payload["FilterOptionsRequest"]["SearchOptions"].append("RohsCompliant")

    try:

        res = session_dk.post(url, json=payload, headers=headers,timeout=(5, 12)) #or requests
        
        if res.status_code in [429,401,403]: 

                return {"Erreur" : f"Conexion API échouée (Erreur : {res.status_code})"}
        data = res.json()
        
        parts = data.get('ExactMatches', [])
        # print(json.dumps(data, indent=2, ensure_ascii=False))        
        if not parts and data.get('Products'):
            parts = data.get('Products', [])
        
        if res.status_code == 200 and parts:
            toutes_offres = []  
            alternatives = set()
            PN = None
            CategoryID= None
            Parameter=[]
            for index, prod in enumerate(parts):
                fabricant = ""
                datasheet = ""
                status = "Unknown"
                boitier=""
                temp_fonc=""
                Dimensions=""
                ref_digikey = prod.get("ManufacturerProductNumber")
                # On récupère les informations génériques sur le premier composant valide
                fabricant = prod.get("Manufacturer", {}).get("Name", "")
                
                datasheet = prod.get("DatasheetUrl", "")
                status_dict = prod.get("ProductStatus", {})
                status = status_dict.get("Status", "Unknown") if isinstance(status_dict, dict) else "Unknown"
                
                MSL = info_MSL(prod.get("Classifications","").get("MoistureSensitivityLevel",""))

                touts_conditionnement = []
                if not Type_Research and not ref_digikey.lower().replace("-", "").startswith(keywords[0].lower().replace("-", "")):
                    # alternatives.add(f"{ref_digikey}")
                    continue

                if not CategoryID : 
                    current = prod.get("Category",{})
                    while current.get("ChildCategories"):
                        # Prend la première branche enfant (généralement unique dans la fiche d'un produit)
                        current = current["ChildCategories"][0]
                    CategoryID = current.get("CategoryId",None)
                if not Parameter : 
                    current = prod.get("Parameters",None)
                    for param in current:
                        paramederid= param.get("ParameterId",None)
                        valueid = param.get("ValueId",None)
                        if valueid and paramederid:
                            Parameter.append({
                                "ParameterId" : paramederid,
                                "FilterValues" : [{"Id":valueid }]
                            })
                #OFFRES
                for var in prod.get("ProductVariations", []):
                    conditionnement = var.get("PackageType", {}).get("Name", "Inconnu")
                    if not PN : PN = var.get("DigiKeyProductNumber",None)
                    stock = var.get("QuantityAvailableforPackageType", 0)
                    # Ajout visuel des frais de bobinage si applicables
                    frais_reel = var.get("DigiReelFee", 0.0)
                    if frais_reel > 0:
                        conditionnement += f" (+{frais_reel}€)"
                    
                    # Construction de la grille tarifaire
                    prix_list = []
                    standard_pricing = var.get("StandardPricing", [])
                    for p in standard_pricing:
                        prix_list.append({
                            "Quantite": p.get("BreakQuantity"),
                            "Prix_Unitaire": p.get("UnitPrice")
                        })
                        
                    # Priorité au MOQ fourni dans la variation, sinon on prend le premier palier de prix
                    moq = var.get("MinimumOrderQuantity")
                    if not moq and standard_pricing:
                        moq = standard_pricing[0].get("BreakQuantity", 1)
                    elif not moq:
                        moq = 1
                        
                    touts_conditionnement.append({
                        "Distributeur": "DigiKey",
                        "Conditionnement": conditionnement,
                        "Stock_Disponible": stock,
                        "MOQ": moq,
                        "Prix": prix_list,
                    })
                for param in prod.get("Parameters"):
                    valueLabel = param.get("ParameterText")
                    value = param.get("ValueText")
                    if value!="-" :
                        match valueLabel:
                            case "Température de fonctionnement":
                                temp_fonc = value
                            case "Boîtier":
                                boitier = value
                            case "Taille /dimension":
                                Dimensions = value
                        # touts_parameters.append({
                        #     "Nom" : valueLabel,
                        #     "Value" : value
                        # })

                toutes_offres.append({
                    "REF" : ref_digikey,
                    "fabricant": fabricant,
                    "datasheet": datasheet,
                    "status": status,
                    "Description" : prod.get("Description",{}).get("DetailedDescription","") ,
                    "Package" : touts_conditionnement,
                    "Rohs" : prod.get("Classifications","").get("RohsStatus",""),
                    "Reach" : prod.get("Classifications","").get("ReachStatus",""),
                    "boitier":boitier,
                    "Dimensions":Dimensions,
                    "Temp_fonc": temp_fonc,
                    "Temp_stock" : MSL.get("stockage",""),
                    "humidity": MSL.get("humidite",""),
                    "Floor_life" : MSL.get("Floor Life","")
                })
            if toutes_offres :
                return {
                        "offres": toutes_offres,
                        "alternatives": list(alternatives),
                        "CategoryID" : CategoryID,
                        "Parameters": Parameter,
                        "PN" : PN
                    }
            else :
                return {"Erreur": f"Veuillez vérifier la syntaxe du MPN"}
        return {"Erreur" : "Aucun produits trouvés"}
    except Exception as e:
        logger.info(f" [Crash Python/Réseau] Erreur sur {mpn} : {e}")
        return {"Erreur" : f"Crash {mpn} : {e}"}

def query_digikey_sub(mpn,token_digykey):
    """Recherche les substituts d'une référence avec l'outil Cross-Reference de DigiKey.

    Parameters
    ----------
    mpn : str
        Référence recherchée (le premier mot est utilisé).
    token_digykey : str | None
        Jeton d'accès (cf. `get_digikey_token`).

    Returns
    -------
    dict
        {"Status": "Success", "content": [(mpn_substitut, type), ...]}, sans doublon,
        trié par type de substitution (direct, upgrade, similar / parametric
        equivalent, autres) ; ou {"Status": "Failed", "content": message}.
    """
    keywords = mpn.split()
    mpn_encode = urllib.parse.quote(keywords[0], safe='')
    if token_digykey == None : return {"Status": "Failed","content" : "Token API échoué OU Erreur réseau"}
    DIGIKEY_CLIENT_ID= os.getenv("DIGIKEY_CLIENT_ID")
    url=f"https://api.digikey.com/products/v4/search/{mpn_encode}/substitutions"
    if token_digykey == None : return {"Status": "Failed","content" :"Token API échoué OU Erreur réseau"}
    headers = {
        "Authorization": f"Bearer {token_digykey}",
        "X-DIGIKEY-Client-Id": DIGIKEY_CLIENT_ID,
        "X-DIGIKEY-Locale-Site": "FR", 
        "X-DIGIKEY-Locale-Language": "fr", 
        "X-DIGIKEY-Locale-Currency": "EUR",
        "Content-Type": "application/json"
    }

    try:

        res = requests.get(url, headers=headers)
        if res.status_code in [429,401,403]: 
            return {"Status": "Failed","content" : "Conexion API échouée"}
        data = res.json()
        # print(json.dumps(data, indent=2, ensure_ascii=False))  
        parts = data.get('ProductSubstitutes', [])
        if res.status_code == 200 and parts!=[]:
            liste:list[str]=[
                (part.get("ManufacturerProductNumber", ""), part.get("SubstituteType", ""))
                for part in parts
            ]
            PRIORITE_SUBSTITUTE = {
                "direct": 0,
                "upgrade": 1,
                "similar": 2,
                "parametric equivalent" :2 ,
            }
            unique_sorted = sorted(
                set(liste),
                key=lambda item: (
                    PRIORITE_SUBSTITUTE.get((item[1] or "").strip().lower(), len(PRIORITE_SUBSTITUTE)),
                    (item[1] or "").strip().lower(),
                    (item[0] or "").strip().lower(),
                ),
            )
            return {"Status": "Success","content":unique_sorted}
        else:
            return {"Status": "Failed","content":"Erreur Inconnue"}

    except Exception as e:
        logger.info(f" [Crash Python/Réseau] Erreur sur {mpn} : {e}")
        return {"Status": "Failed","content" : f"Erreur de code : {e}"}

#API MOUSER
def query_mouser(mpn:str,Actif,Rohs,Type_Research):
    """Interroge l'API Mouser.

    Selon les paramètres, la requête est une recherche par mots-clés (5 résultats
    au maximum), par référence et fabricant (si le fabricant figure dans
    `Dico_Mouser`) ou par référence seule. Les produits dont la référence fabricant
    est "N/A" sont ignorés. Le statut vaut `LifecycleStatus`, ou "Active" lorsque
    Mouser n'en indique pas.

    Parameters
    ----------
    mpn : str
        Référence recherchée, éventuellement suivie du nom du fabricant ("MPN Fabricant").
    Actif : bool
        Si True, ne retient que les produits actifs.
    Rohs : bool
        Si True, ne retient que les produits conformes RoHS.
    Type_Research : bool
        True : recherche par mots-clés ; False : seuls les produits dont la
        référence correspond au premier mot de `mpn` (et au fabricant indiqué, le
        cas échéant) sont conservés.

    Returns
    -------
    dict
        En cas de succès : {"offres": [...], "alternatives": [...], "Descriptions":
        [...]} où `alternatives` regroupe les remplacements suggérés par Mouser ;
        sinon {"Erreur": message}.
    """
    Search_Request = ""
    payload={}
    MOUSER_API_KEY= os.getenv("MOUSER_API_KEY")
    keywords = mpn.split()
    if Type_Research :
        url = f"https://api.mouser.com/api/v1/search/keyword?apiKey={MOUSER_API_KEY}"
        Search_Request="SearchByKeywordRequest"
        payload={
            Search_Request: {
                "keyword": mpn,
                "records": 5,
                "searchWithYourSignUpLanguage":"true",
                "partSearchOptions": "2"
            }
        }
    else :
        Manufacturer = " ".join(keywords[1:])
        if Manufacturer in Dico_Mouser :
            url = f"https://api.mouser.com/api/v2/search/partnumberandmanufacturer?apiKey={MOUSER_API_KEY}"
            Search_Request="SearchByPartMfrNameRequest"
            payload={
                        Search_Request: {
                            "mouserPartNumber": keywords[0],
                            "manufacturerName": Manufacturer,
                            "partSearchOptions": "2"
                        }
                    } 
        else:
            url = f"https://api.mouser.com/api/v2/search/partnumber?apiKey={MOUSER_API_KEY}"
            Search_Request="SearchByPartRequest"
            payload={
                        Search_Request: {
                            "mouserPartNumber": keywords[0],
                            "partSearchOptions": "2"
                        }
            } 
    
    
    if Actif and Rohs:
            payload[Search_Request]["PartSearchOptions"] = "Active,RoHS"   
    elif Actif :
            payload[Search_Request]["PartSearchOptions"] = "Active"
    elif Rohs :
            payload[Search_Request]["PartSearchOptions"] = "RoHS"
    #print(payload)
    try:
        res = session_ms.post(url, json=payload, headers={'Content-Type': 'application/json'},timeout=(5, 12))
        # print(json.dumps(res.json(), indent=2, ensure_ascii=False))
        donnees_json = res.json() or {}
        search_results = donnees_json.get('SearchResults') or {}
        parts = search_results.get('Parts') or []
        
        if res.status_code == 200 and parts :
            # print(json.dumps(parts, indent=2, ensure_ascii=False))
            toutes_offres = []
            alternatives = set()
            all_description = []
            for  prod in parts:
                description = prod.get("Description","")
                if description:
                    all_description.append(description)
                fabricant = ""
                datasheet = ""
                status = "Unknown"
                boitier=""
                temp_fonc=""
                temp_stock=""
                humidity=""
                Dimensions=""
                ManufacturerPartNumber = prod.get("ManufacturerPartNumber")
                if ManufacturerPartNumber == "N/A":
                    continue

                if not Type_Research and not ManufacturerPartNumber.lower().replace("-", "").startswith(keywords[0].lower().replace("-", "")) and keywords[0].lower().replace("-", "")!=prod.get("MouserPartNumber").lower().replace("-", ""):
                    # alternatives.add(ManufacturerPartNumber)
                    continue
                
                fabricant = prod.get("Manufacturer", "")
                if len(keywords)>1 and not Type_Research and not are_same_manufacturer(fabricant," ".join(keywords[1:])):
                    continue
                datasheet = prod.get("DataSheetUrl", "")
                status = prod.get("LifecycleStatus", "Unknown") 
                if not status:
                    status = "Actif" if int(prod.get("AvailabilityInStock", "0") or "0") > 0 and prod.get("LeadTime", "0")!= "0 Jours" else "Autre"
                spec = prod.get("Description",None)
                remplacement = prod.get("SuggestedReplacement", "")
                if remplacement:
                    alternatives.add(remplacement)
                    
                conditionnement = "Standard"
                attributes = prod.get("ProductAttributes", [])
                cond_list = [attr.get("AttributeValue") for attr in attributes if attr.get("AttributeName") == "Conditionnement"]
                if cond_list:
                    # Si Mouser liste plusieurs conditionnements (ex: Reel / Cut Tape), on les fusionne
                    conditionnement = " / ".join(cond_list)

                stock_str = str(prod.get("AvailabilityInStock", "0") or "0")
                stock_clean = ''.join(filter(str.isdigit, stock_str))
                stock = int(stock_clean) if stock_clean else 0


                

                moq_str = str(prod.get("Min", "1") or "1")
                moq_clean = ''.join(filter(str.isdigit, moq_str))
                moq = int(moq_clean) if moq_clean else 1
                
                prix_list = []
                for p in prod.get("PriceBreaks", []):
                    try:
                        price_clean = p.get("Price", "0").replace('€', '').replace('$', '').replace(' ', '').replace(',', '.')
                        prix_list.append({
                            "Quantite": p.get("Quantity"),
                            "Prix_Unitaire": float(price_clean)
                        })
                    except ValueError:
                        continue
                
                
                toutes_offres.append({
                    "fabricant": fabricant,
                    "datasheet": datasheet,
                    "status": status,
                    "REF" : prod.get("ManufacturerPartNumber"),
                    "Description" : description,
                    "Package": [{
                        "Distributeur": "Mouser",
                        "Conditionnement" : conditionnement,
                        "Stock_Disponible": stock,
                        "MOQ": moq,
                        "Prix": prix_list
                        }],
                    "Rohs" : prod.get("ROHSStatus",""),
                    "Reach" : prod.get("REACH-SVHC",[""])[0] or "",
                    "Floor_life":"",
                    "boitier":boitier,
                    "Dimensions":Dimensions,
                    "Temp_fonc": temp_fonc,
                    "Temp_stock" : temp_stock,
                    "humidity": humidity
                    
                })

            if toutes_offres:
                return {
                        "offres": toutes_offres,
                        "alternatives": list(alternatives),
                        "Descriptions" : all_description
                    }
            else :
                return {"Erreur": f"Veuillez vérifier la syntaxe du MPN"}

        
        if res.status_code in [429,401,403] : 
            return {"Erreur" : f"Conexion API échouée (Erreur {res.status_code})"}
        if donnees_json.get("Errors",[]):
            raison = donnees_json.get("Errors",[])[0].get("PropertyName","Inconnue")
            return {"Erreur" : f"Conexion API échouée (raison {raison})"}
        return {"Erreur" : "Aucun produits trouvés"}
        
    except Exception as e:
            logger.info(f" [Crash Python/Réseau] Erreur sur {mpn} : {e}")
            return {"Erreur" : f"Crash : {e}"}

#API FERNELL
def query_element14(mpn,Actif,Rohs,Type_Research,store_id):
    """Interroge l'API element14 / Farnell / Newark pour une boutique donnée.

    Les attributs du produit alimentent les champs techniques : températures
    d'utilisation, dimensions, RoHS, boîtier et MSL.

    Parameters
    ----------
    mpn : str
        Référence recherchée, éventuellement suivie du nom du fabricant ("MPN Fabricant").
    Actif : bool
        Si True, ne retient que les produits actifs (`lifecycleState`).
    Rohs : bool
        Si True, ne retient que les produits conformes RoHS.
    Type_Research : bool
        True : recherche par mots-clés ("any:") ; False : recherche par référence
        fabricant, avec contrôle de la référence et du fabricant.
    store_id : str
        Boutique interrogée : "farnell_fr", "farnell_de", "newark_us" ou "element14_sg".

    Returns
    -------
    dict
        En cas de succès : {"offres": [...], "alternatives": [], "Descriptions":
        [...], "Parameters": [...]} où `Parameters` contient les attributs bruts de
        chaque produit ; sinon {"Erreur": message}.
    """
    # Endpoint de l'API element14/Farnell
    url = "https://api.element14.com/catalog/products"
    FARNELL_API_KEY= os.getenv("FARNELL_API_KEY")
    stores = {
        # Europe
        "farnell_fr": ["fr.farnell.com","Farnell"],
        "farnell_de": ["de.farnell.com","Farnell"],

        # Amérique du Nord
        "newark_us": ["www.newark.com","Newark"],

        # Asie-Pacifique
        "element14_sg": ["sg.element14.com","Element14"],
    }
    params = {
           # Recherche par référence fabricant
        "storeInfo.id": stores[store_id][0],       # Boutique choisie via store_id
        "resultsSettings.offset": 0,  
        "resultsSettings.numberOfResults" : 5,
        "resultsSettings.responseGroup": "large", # Nécessaire pour prix et stock
        "callInfo.responseDataFormat": "json",  # Force la réponse au format JSON
        "callInfo.apiKey": FARNELL_API_KEY,
    }
    keywords= mpn.split()
    if Type_Research :
        params["term"] =  f"any:{mpn}" 
    else :
        
        params["term"] =  f"manuPartNum:{keywords[0]}"

    if Actif :
        params["lifecycleState"]="Active"
    if Rohs :
        params["rohsStatusCode"]="ROHS_COMPLIANT"
    
    headers = {
        "Accept": "application/json"
    }
    
    try:
        res = session_fn.get(url, params=params,headers=headers,timeout=(5, 12))
        if res.status_code == 200:
            data = res.json()
            # print(json.dumps(data, indent=2, ensure_ascii=False))
            search_return = data.get("manufacturerPartNumberSearchReturn", {}) or {}
            parts = search_return.get("products", [])
    
            if not parts and data.get("keywordSearchReturn"):
                parts = data.get("keywordSearchReturn", {}).get("products", [])
                
            if parts:
                toutes_offres = []
                alternatives = set()
                all_parameters=[]
                all_description = []
                for prod in parts:
                    fabricant = ""
                    datasheet = ""
                    description = ""
                    ref_unique=prod.get("id", None)
                    status = "Unknown"
                    ref_farnell = prod.get("translatedManufacturerPartNumber", "")
                    if not Type_Research and not ref_farnell.lower().replace("-", "").startswith(keywords[0].lower().replace("-", "")):
                        # alternatives.add(f"{ref_farnell}")
                        continue

                    
                    fabricant = prod.get("vendorName", "")
                    if len(keywords)>1 and not Type_Research and not are_same_manufacturer(fabricant," ".join(keywords[1:])):
                        continue
                    all_parameters.append(prod.get("attributes",[]))
                    description = prod.get("displayName","")
                    if description:
                        all_description.append(description.split(" - ")[-1])
                    datasheets_list = prod.get("datasheets", [])
                    if datasheets_list:
                        datasheet = datasheets_list[0].get("url", "")
                    
                    status = prod.get("productStatus", "")or "Unknown"

                    conditionnement = prod.get("unitOfMeasure")
                    if prod.get("packaging"):
                        conditionnement += f" ({prod.get('packaging')})"

                    is_reeling = prod.get("reeling", False)
                    if is_reeling:
                        conditionnement += " [+ Option Reeling/Mini-Bobine]"

                    stock_info = prod.get("stock", {})
                    stock_dispo = int(stock_info.get("level", 0))
                    boitier=""
                    temp_fonc=""
                    Dimensions=""
                    rohs = ""
                    reach= ""
                    MSL={}
                    for param in prod.get("attributes"):
                        valueLabel = param.get("attributeLabel")
                        value = param.get("attributeValue")
                        match valueLabel:
                            case "rohsCompliant":
                                rohs = value
                            case "Boîtier de condensateur":
                                boitier=value
                            case "Température d'utilisation min":
                                temp_fonc = value +" "+ param.get("attributeUnit","") + temp_fonc
                            case "Température d'utilisation Max.":
                                temp_fonc = temp_fonc + " to " + value +" "+ param.get("attributeUnit","")
                            case "Largeur du produit":
                                Dimensions = Dimensions + " x " + value +" "+ param.get("attributeUnit","")
                            case "Longueur du produit":
                                Dimensions =  value+Dimensions
                            case "MSL":
                                MSL= info_MSL(value)


                                 

                        # if valueLabel not in ["tariffCode","euEccn", "Gamme de produit" ,"isCanonical","MSL","productTraceability","usEccn"] and value!="-" :
                        #     #Récupération ROSH:
                        #     if valueLabel =="rohsCompliant":
                                
                        #     else : 
                        #         touts_parameters.append({
                        #             "Nom" : valueLabel,
                        #             "Value" : value,
                        #         })
                    moq = int(prod.get("minOrderQty", 1))
                    
                    prix_list = []
                    for price_break in prod.get("prices", []):
                        try:
                            prix_list.append({
                                "Quantite": int(price_break.get("from", 1)),
                                "Prix_Unitaire": float(price_break.get("cost", 0))
                            })
                        except (ValueError, TypeError):
                            continue
                            

                    toutes_offres.append({
                            "fabricant": fabricant,
                            "datasheet": datasheet,
                            "status": status,
                            "REF" : ref_farnell,
                            "Description" : description ,
                            "Package" :[{
                                "Distributeur": stores[store_id][1],
                                "Conditionnement" : conditionnement,
                                "Stock_Disponible": stock_dispo,
                                "MOQ": moq,
                                "Prix": prix_list,
                            }],
                            "Rohs" : rohs,
                            "Reach" : reach,
                            "boitier":boitier,
                            "Dimensions":Dimensions,
                            "Temp_fonc": temp_fonc,
                            "Temp_stock" : MSL.get("stockage",""),
                            "humidity": MSL.get("humidite",""),
                            "Floor_life" : MSL.get("Floor Life","")
                        })

                if toutes_offres :
                    return {
                            "offres": toutes_offres,
                            "alternatives": list(alternatives),
                            "Descriptions":all_description,
                            "Parameters" : all_parameters
                    }
                else :
                    return {"Erreur": f"Veuillez vérifier la syntaxe du MPN"}
                
        elif res.status_code in [429,401,403]: 
            return {"Erreur" : f"Conexion API échouée (Erreur : {res.status_code}) -> {res.text[:300]}"}
        return {"Erreur" : "Aucun produits trouvés"}
    except Exception as e:
        logger.info(f" [Crash Python/Réseau] Erreur sur {mpn} : {e}")
        return {"Erreur" : f"Erreur code : {e}"}

def query_element14_rate_limited(*args, **kwargs):
    """Appelle `query_element14` en espaçant les appels d'au moins `DELAI_MIN_FARNELL` secondes.

    Un verrou global sérialise les appels de tous les threads afin de respecter la
    limite de débit de l'API.

    Parameters
    ----------
    *args, **kwargs
        Transmis tels quels à `query_element14`.

    Returns
    -------
    dict
        Résultat de `query_element14`.
    """
    global dernier_appel_farnell
    with farnell_lock:
        maintenant = time.monotonic()
        attente = DELAI_MIN_FARNELL - (maintenant - dernier_appel_farnell)
        if attente > 0:
            time.sleep(attente)
        dernier_appel_farnell = time.monotonic()
        return query_element14(*args, **kwargs)

#API FUTURE ELECTRONICS
def query_future_electronics(mpn, Actif, Rohs, Type_Research):
    """Interroge l'API Future Electronics (recherche "starts_with" sur la référence).

    Les attributs du produit alimentent le statut (`productLifeCycle`), le
    fabricant, le conditionnement, le MOQ, la description et le statut RoHS.

    Parameters
    ----------
    mpn : str
        Référence recherchée, éventuellement suivie du nom du fabricant ("MPN Fabricant").
    Actif, Rohs : bool
        Paramètres conservés pour une signature commune aux fonctions `query_*`.
    Type_Research : bool
        True : la chaîne complète est recherchée ; False : seul le premier mot est
        recherché, avec contrôle du fabricant éventuel.

    Returns
    -------
    dict
        {"offres": [...], "alternatives": []} en cas de succès ; {"Erreur": message} sinon.
    """
    # Point d'accès de recherche par référence de l'API Future Electronics (v1)
    url = "https://api.futureelectronics.com/api/v1/pim-future/lookup" 
    FUTURE_ELECTRONICS_KEY= os.getenv("FUTURE_ELECTRONICS_KEY")
    keywords= mpn.split()
    # Authentification par clé de licence (en-tête x-orbweaver-licensekey)
    headers = {
        "Accept": "application/json",
        "x-orbweaver-licensekey": FUTURE_ELECTRONICS_KEY, # Variable d'environnement FUTURE_ELECTRONICS_KEY
        "Content-Type": "application/json"
    }
    
    # Paramétrage de la requête
    params = {
        "part_number": mpn if (Type_Research) else keywords[0],
        "lookup_type" : "starts_with"
    }

        
    try:
        res = session_fe.get(url, params=params, headers=headers,timeout=(5, 12))
        if res.status_code == 200:
            data = res.json()
            # print(json.dumps(data, indent=2, ensure_ascii=False))  
            # Les offres sont listées sous la clé 'offers'
            parts = data.get("offers", []) 
            
            if parts:
                toutes_offres = []
                alternatives = set()
                
                
                for prod in parts:
                    fabricant = ""
                    datasheet = ""
                    status = "Unknown"
                    # Mapping des clés spécifiques à Future Electronics
                    ref_future = prod.get("part_id", "").get("mpn","")
                    
                    if not ref_future.lower().replace("-", "").startswith(keywords[0].lower().replace("-", "")):
                        # alternatives.add(f"{ref_future}")
                        continue

                    
                    verif = prod.get("documents", [{}])
                    if verif!=[]:
                        datasheet = verif[0].get("url","")
                    
                    
                    # # Récupération du stock
                    stock_dispo = prod.get("quantities", {}).get("quantity_available",0)

                    # Extraction des attributs techniques
                    rohs_status = ""
                    reach_status = ""
                    description=""
                    for param in prod.get("part_attributes", []):
                        valueLabel = param.get("name")
                        
                        value = param.get("value")
                        match valueLabel:
                            case "quantity_minimum":
                                moq = int(value)
                                continue
                            case "packageType":
                                conditionnement = value
                                continue
                            case "productLifeCycle":
                                status = value
                                continue
                            case "rohs" :
                                rohs_status = value
                                continue
                            case "manufacturerName" :
                                fabricant = value
                                continue
                            case "description (en)":
                                description = value

                    if len(keywords)>1 and not Type_Research and not are_same_manufacturer(fabricant," ".join(keywords[1:])):
                        continue
                    # Extraction de la grille tarifaire
                    prix_list = []
                    for price_break in prod.get("pricing", []):
                        try:
                            prix_list.append({
                                "Quantite": int(price_break.get("quantity_from", 1)),
                                "Prix_Unitaire": float(price_break.get("unit_price", 0))
                            })
                        except (ValueError, TypeError):
                            continue
                            
                    # Ajout de l'offre à la liste
                    toutes_offres.append({
                            "fabricant": fabricant,
                            "datasheet": datasheet,
                            "status": status,
                            "REF": ref_future,
                            "Description" :description, 
                            "Package": [{
                                "Distributeur": "Future Electronics",
                                "Conditionnement": conditionnement,
                                "Stock_Disponible": stock_dispo,
                                "MOQ": moq,
                                "Prix": prix_list,
                            }],
                            "Rohs": rohs_status,
                            "Reach": reach_status,
                            "Temp_fonc":"",
                            "Temp_stock":"",
                            "humidity":"",
                            "Floor_life":"",
                            "Dimensions":"",
                            "boitier":""
                        })

                if toutes_offres !=[]:
                    return {
                            "offres": toutes_offres,
                            "alternatives": list(alternatives),
                        }
                else :
                    return {"Erreur": f"Veuillez vérifier la syntaxe du MPN"}
            else:
                return {"Erreur": f"Aucune produits trouvés"}
        elif res.status_code in [401, 403, 429,406]: 
            return {"Erreur": f"Connexion API échouée (Erreur {res.status_code})"}


    except Exception as e:
        logger.info(f" [Crash Python/Réseau] Erreur sur {mpn} chez Future Electronics : {e}")
        return {"Erreur": f"Erreur Code {e}"}

#Normalistion status Produits
def normalize_status(raw_status):
    """Normalise le statut de cycle de vie renvoyé par un distributeur.

    Les tests sont appliqués dans l'ordre suivant sur le texte en minuscules :
        1. "Actif"          : direct_ship, acti(f/ve), production, stocked, new ;
        2. "Obsolète"       : obsol, eol, discontinued, end of life,
                              no_longer_manufactured, restricted ;
        3. "Non Recommandé" : nrnd, « pas pour les nouvelles conceptions »,
                              not recommended (for new designs).

    Parameters
    ----------
    raw_status : Any
        Statut brut du distributeur.

    Returns
    -------
    str
        "Actif", "Obsolète", "Non Recommandé", "Autre" (statut non reconnu) ou
        "Inconnu" (statut vide).
    """
    if not raw_status: return "Inconnu"
    s = str(raw_status).lower()
    if "direct_ship" in s or "acti" in s or "production" in s or "stocked" in s or 'new' in s: return "Actif"
    if "obsol" in s or "eol" in s or "discontinued" in s or "end of life"  in s or 'no_longer_manufactured' in s or "restricted" in s: return "Obsolète"
    if "nrnd" in s or "pas pour les nouvelles conceptions" in s or "not recommended for new designs" in s or"not recommended" in s: return "Non Recommandé"
    return "Autre"


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    # response = query_mouser("771-BAS716-T/R",True,True,False)
    extras = {
        "CategoryFilter" : {"Id":280},
        "ParameterFilters" : [
    {
      "ParameterId": 570,
      "FilterValues": [
        {
          "Id": "407938"
        }
      ]
    },
    {
      "ParameterId": 2071,
      "FilterValues": [
        {
          "Id": "75 V"
        }
      ]
    },
    {
      "ParameterId": 914,
      "FilterValues": [
        {
          "Id": "145788"
        }
      ]
    },
    {
      "ParameterId": 2261,
      "FilterValues": [
        {
          "Id": "1.25 V @ 150 mA"
        }
      ]
    },
    {
      "ParameterId": 143,
      "FilterValues": [
        {
          "Id": "407971"
        }
      ]
    },
    {
      "ParameterId": 552,
      "FilterValues": [
        {
          "Id": "3 µs"
        }
      ]
    },
    {
      "ParameterId": 2269,
      "FilterValues": [
        {
          "Id": "5 nA @ 75 V"
        }
      ]
    },
    {
      "ParameterId": 718,
      "FilterValues": [
        {
          "Id": "168575"
        }
      ]
    
    }]}
    token = get_digikey_token()

    response = query_element14("5206052-3", False,False,False,"farnell_fr")
    # print(response)
    # response = query_digikey("BAS116T,115",get_digikey_token(),False,True,False)
    # print(json.dumps(response,indent=2,ensure_ascii=False))


    #06033C104KAT2A AVX,IRLML2502TRPBF,SKRNPME010