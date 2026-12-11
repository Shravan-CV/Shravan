from __future__ import annotations

import io
import json
import os
import re
import sqlite3
import textwrap
import uuid
from collections import Counter
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageOps, ImageDraw, ImageFont

# Optional document readers. The app gives a clear message if a dependency is missing.
try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None
try:
    from docx import Document
except Exception:
    Document = None

# PDF generation
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as PDFImage,
    LongTable, PageBreak, KeepTogether
)

# Charts for PDF. Matplotlib is optional; Pillow fallback keeps the app working
# when matplotlib is not installed in the local virtual environment.
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except Exception:
    plt = None

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
UPLOAD_DIR = APP_DIR / "uploads"
REPORT_DIR = APP_DIR / "reports"
LITERATURE_DIR = APP_DIR / "literature"
DB_PATH = DATA_DIR / "microplastic_history.sqlite"
MAX_IMAGES = 20
MAX_IMAGE_MB = 8
MAX_BATCH_MB = 80
MAX_DOC_MB = 15
MAX_REFERENCE_CHARS = 90000

for folder in (DATA_DIR, UPLOAD_DIR, REPORT_DIR, LITERATURE_DIR):
    folder.mkdir(parents=True, exist_ok=True)

# -----------------------------
# Languages (interface/report labels)
# -----------------------------
LANGUAGES = {
    "English": "en", "ಕನ್ನಡ": "kn", "हिन्दी": "hi",
    "தமிழ்": "ta", "తెలుగు": "te", "മലയാളം": "ml"
}

TRANSLATIONS = {
    "en": {
        "title": "Microplastic Research & Image Analysis Laboratory",
        "subtitle": "Multi-image screening, literature-supported interpretation and research reporting",
        "tab_analyse": "Image analysis", "tab_literature": "Literature & Research", "tab_history": "History & records",
        "language": "Website and report language", "project": "Project details", "project_title": "Study title",
        "researcher": "Researcher / student", "institution": "Institution", "department": "Department",
        "guide": "Project guide / supervisor", "sample_id": "Sample / batch ID", "river": "River / water body",
        "location": "Sampling location", "district": "District", "state": "State", "collection_date": "Collection date",
        "collection_time": "Collection time", "volume": "Water sample volume", "filter": "Filter pore size",
        "magnification": "Microscope magnification", "calibration": "Calibration (µm per pixel)",
        "latitude": "Latitude", "longitude": "Longitude", "method": "Sample preparation and imaging method",
        "confirmation": "Chemical confirmation status", "notes": "Additional observations",
        "upload_images": "Upload microscope images (up to 25 at a time)", "analyze": "Analyze all uploaded images",
        "min_area": "Minimum object area (pixels²)", "max_area": "Maximum object area (pixels²)",
        "blur": "Noise-reduction blur", "contrast": "Particle/background contrast",
        "dark_light": "Dark particles on light background", "light_dark": "Light particles on dark background",
        "summary": "Screening summary", "count": "Suspected objects", "class_chart": "Particle morphology chart",
        "map": "Sampling location map", "pdf": "Generate professional PDF & save to history",
        "docs": "Upload literature, reports or notes", "docs_help": "PDF, DOCX, TXT and Markdown are supported.",
        "extract": "Read uploaded documents", "ask": "Ask the literature assistant", "question": "Your research question",
        "ai_analyse": "Generate offline research interpretation", "history": "Saved analysis history", "download": "Download PDF report",
        "polymer_warning": "Polymer identity cannot be confirmed from visible appearance. Use FTIR, Raman or another validated chemical method.",
        "parent_warning": "Parent product/source is a tentative hypothesis from shape and context, not a confirmed identification.",
    },
    "kn": {
        "title": "ಮೈಕ್ರೋಪ್ಲಾಸ್ಟಿಕ್ ಸಂಶೋಧನೆ ಮತ್ತು ಚಿತ್ರ ವಿಶ್ಲೇಷಣಾ ಪ್ರಯೋಗಾಲಯ",
        "subtitle": "ಬಹು-ಚಿತ್ರ ಪರಿಶೀಲನೆ, ಸಾಹಿತ್ಯ ಆಧಾರಿತ ವಿಶ್ಲೇಷಣೆ ಮತ್ತು ಸಂಶೋಧನಾ ವರದಿ",
        "tab_analyse": "ಚಿತ್ರ ವಿಶ್ಲೇಷಣೆ", "tab_literature": "ಸಾಹಿತ್ಯ ಮತ್ತು ಸಂಶೋಧನೆ", "tab_history": "ಇತಿಹಾಸ ಮತ್ತು ದಾಖಲೆಗಳು",
        "language": "ವೆಬ್‌ಸೈಟ್ ಮತ್ತು ವರದಿ ಭಾಷೆ", "project": "ಯೋಜನೆಯ ವಿವರಗಳು", "project_title": "ಅಧ್ಯಯನದ ಶೀರ್ಷಿಕೆ",
        "researcher": "ಸಂಶೋಧಕ / ವಿದ್ಯಾರ್ಥಿ", "institution": "ಸಂಸ್ಥೆ", "department": "ವಿಭಾಗ", "guide": "ಯೋಜನಾ ಮಾರ್ಗದರ್ಶಕ",
        "sample_id": "ಮಾದರಿ / ಬ್ಯಾಚ್ ಐಡಿ", "river": "ನದಿ / ಜಲಮೂಲ", "location": "ಮಾದರಿ ಸಂಗ್ರಹ ಸ್ಥಳ", "district": "ಜಿಲ್ಲೆ", "state": "ರಾಜ್ಯ",
        "collection_date": "ಸಂಗ್ರಹ ದಿನಾಂಕ", "collection_time": "ಸಂಗ್ರಹ ಸಮಯ", "volume": "ನೀರಿನ ಮಾದರಿ ಪ್ರಮಾಣ", "filter": "ಫಿಲ್ಟರ್ ರಂಧ್ರದ ಗಾತ್ರ",
        "magnification": "ಸೂಕ್ಷ್ಮದರ್ಶಕ ವರ್ಧನೆ", "calibration": "ಮಾಪನಾಂಕನ (µm ಪ್ರತಿ ಪಿಕ್ಸೆಲ್)", "latitude": "ಅಕ್ಷಾಂಶ", "longitude": "ರೇಖಾಂಶ",
        "method": "ಮಾದರಿ ತಯಾರಿ ಮತ್ತು ಚಿತ್ರ ವಿಧಾನ", "confirmation": "ರಾಸಾಯನಿಕ ದೃಢೀಕರಣ ಸ್ಥಿತಿ", "notes": "ಹೆಚ್ಚುವರಿ ಗಮನಿಕೆಗಳು",
        "upload_images": "ಸೂಕ್ಷ್ಮದರ್ಶಕ ಚಿತ್ರಗಳನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ (ಒಂದೇ ಬಾರಿ 25 ವರೆಗೆ)", "analyze": "ಎಲ್ಲ ಚಿತ್ರಗಳನ್ನು ವಿಶ್ಲೇಷಿಸಿ",
        "min_area": "ಕನಿಷ್ಠ ವಸ್ತು ವಿಸ್ತೀರ್ಣ", "max_area": "ಗರಿಷ್ಠ ವಸ್ತು ವಿಸ್ತೀರ್ಣ", "blur": "ಶಬ್ದ ಕಡಿತ ಬ್ಲರ್", "contrast": "ಕಣ / ಹಿನ್ನೆಲೆ ವ್ಯತ್ಯಾಸ",
        "dark_light": "ಬೆಳಕಿನ ಹಿನ್ನೆಲೆಯಲ್ಲಿ ಕಪ್ಪು ಕಣಗಳು", "light_dark": "ಕಪ್ಪು ಹಿನ್ನೆಲೆಯಲ್ಲಿ ಬೆಳಕಿನ ಕಣಗಳು", "summary": "ಪರಿಶೀಲನಾ ಸಾರಾಂಶ",
        "count": "ಶಂಕಿತ ವಸ್ತುಗಳು", "class_chart": "ಕಣಗಳ ಆಕಾರ ವರ್ಗ ಚಾರ್ಟ್", "map": "ಮಾದರಿ ಸ್ಥಳ ನಕ್ಷೆ", "pdf": "ವೃತ್ತಿಪರ PDF ರಚಿಸಿ ಮತ್ತು ಇತಿಹಾಸದಲ್ಲಿ ಉಳಿಸಿ",
        "docs": "ಸಾಹಿತ್ಯ, ವರದಿ ಅಥವಾ ಟಿಪ್ಪಣಿಗಳನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ", "docs_help": "PDF, DOCX, TXT ಮತ್ತು Markdown ಬೆಂಬಲಿತ.",
        "extract": "ಅಪ್‌ಲೋಡ್ ಮಾಡಿದ ದಾಖಲೆಗಳನ್ನು ಓದಿ", "ask": "ಸಾಹಿತ್ಯ ಸಹಾಯಕನನ್ನು ಕೇಳಿ", "question": "ನಿಮ್ಮ ಸಂಶೋಧನಾ ಪ್ರಶ್ನೆ", "ai_analyse": "ಆಫ್‌ಲೈನ್ ಸಂಶೋಧನಾ ವಿವರಣೆ ರಚಿಸಿ",
        "history": "ಉಳಿಸಿದ ವಿಶ್ಲೇಷಣೆ ಇತಿಹಾಸ", "download": "PDF ವರದಿ ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ",
        "polymer_warning": "ಕಾಣುವ ರೂಪದಿಂದ ಪಾಲಿಮರ್ ಗುರುತನ್ನು ದೃಢೀಕರಿಸಲಾಗುವುದಿಲ್ಲ. FTIR, Raman ಅಥವಾ ಮಾನ್ಯ ರಾಸಾಯನಿಕ ವಿಧಾನ ಬಳಸಿ.",
        "parent_warning": "ಮೂಲ ಉತ್ಪನ್ನ / ಮೂಲ ವಸ್ತುವಿನ ಸೂಚನೆ ಆಕಾರ ಮತ್ತು ಸಂದರ್ಭದ ಆಧಾರದ ತಾತ್ಕಾಲಿಕ ಊಹೆ ಮಾತ್ರ.",
    },
    "hi": {
        "title": "माइक्रोप्लास्टिक अनुसंधान एवं छवि विश्लेषण प्रयोगशाला", "subtitle": "बहु-छवि जाँच, साहित्य-आधारित व्याख्या और शोध रिपोर्ट",
        "tab_analyse": "छवि विश्लेषण", "tab_literature": "साहित्य और शोध", "tab_history": "इतिहास और रिकॉर्ड", "language": "वेबसाइट और रिपोर्ट की भाषा",
        "project": "परियोजना विवरण", "project_title": "अध्ययन का शीर्षक", "researcher": "शोधकर्ता / विद्यार्थी", "institution": "संस्थान", "department": "विभाग", "guide": "परियोजना मार्गदर्शक",
        "sample_id": "नमूना / बैच आईडी", "river": "नदी / जल निकाय", "location": "नमूना स्थान", "district": "जिला", "state": "राज्य", "collection_date": "संग्रह तिथि", "collection_time": "संग्रह समय",
        "volume": "जल नमूने का आयतन", "filter": "फ़िल्टर छिद्र आकार", "magnification": "सूक्ष्मदर्शी आवर्धन", "calibration": "अंशांकन (µm प्रति पिक्सेल)", "latitude": "अक्षांश", "longitude": "देशांतर",
        "method": "नमूना तैयारी और इमेजिंग विधि", "confirmation": "रासायनिक पुष्टि की स्थिति", "notes": "अतिरिक्त अवलोकन", "upload_images": "सूक्ष्मदर्शी छवियाँ अपलोड करें (एक बार में 25 तक)",
        "analyze": "सभी अपलोड की गई छवियों का विश्लेषण करें", "min_area": "न्यूनतम वस्तु क्षेत्रफल", "max_area": "अधिकतम वस्तु क्षेत्रफल", "blur": "शोर कम करने वाला ब्लर",
        "contrast": "कण / पृष्ठभूमि कंट्रास्ट", "dark_light": "हल्की पृष्ठभूमि पर गहरे कण", "light_dark": "गहरी पृष्ठभूमि पर हल्के कण", "summary": "जाँच सारांश", "count": "संदिग्ध वस्तुएँ",
        "class_chart": "कण आकार वर्ग चार्ट", "map": "नमूना स्थान मानचित्र", "pdf": "पेशेवर PDF बनाएँ और इतिहास में सहेजें", "docs": "साहित्य, रिपोर्ट या नोट्स अपलोड करें", "docs_help": "PDF, DOCX, TXT और Markdown समर्थित हैं।",
        "extract": "अपलोड किए गए दस्तावेज़ पढ़ें", "ask": "साहित्य सहायक से पूछें", "question": "आपका शोध प्रश्न", "ai_analyse": "ऑफ़लाइन शोध व्याख्या बनाएँ", "history": "सहेजा गया विश्लेषण इतिहास", "download": "PDF रिपोर्ट डाउनलोड करें",
        "polymer_warning": "दृश्य रूप से पॉलिमर की पुष्टि नहीं की जा सकती। FTIR, Raman या अन्य मान्य रासायनिक विधि का उपयोग करें।", "parent_warning": "मूल उत्पाद / स्रोत केवल आकार और संदर्भ पर आधारित अस्थायी अनुमान है।",
    },
    "ta": {
        "title": "மைக்ரோபிளாஸ்டிக் ஆராய்ச்சி மற்றும் படப் பகுப்பாய்வு ஆய்வகம்", "subtitle": "பல பட ஆய்வு, இலக்கிய ஆதார விளக்கம் மற்றும் ஆராய்ச்சி அறிக்கை",
        "tab_analyse": "படப் பகுப்பாய்வு", "tab_literature": "இலக்கியம் மற்றும் ஆராய்ச்சி", "tab_history": "வரலாறு மற்றும் பதிவுகள்", "language": "இணையதளம் மற்றும் அறிக்கை மொழி",
        "project": "திட்ட விவரங்கள்", "project_title": "ஆய்வுத் தலைப்பு", "researcher": "ஆராய்ச்சியாளர் / மாணவர்", "institution": "நிறுவனம்", "department": "துறை", "guide": "திட்ட வழிகாட்டி", "sample_id": "மாதிரி / தொகுதி ID",
        "river": "ஆறு / நீர்நிலை", "location": "மாதிரி சேகரிப்பு இடம்", "district": "மாவட்டம்", "state": "மாநிலம்", "collection_date": "சேகரிப்பு தேதி", "collection_time": "சேகரிப்பு நேரம்", "volume": "நீர் மாதிரி அளவு",
        "filter": "வடிகட்டி துளை அளவு", "magnification": "நுண்ணோக்கி பெரிதாக்கம்", "calibration": "அளவுத்திருத்தம் (µm / பிக்சல்)", "latitude": "அட்சரேகை", "longitude": "தீர்க்கரேகை", "method": "மாதிரி தயாரிப்பு மற்றும் படமெடுக்கும் முறை",
        "confirmation": "வேதியியல் உறுதிப்படுத்தல் நிலை", "notes": "கூடுதல் குறிப்புகள்", "upload_images": "நுண்ணோக்கிப் படங்களைப் பதிவேற்றவும் (ஒரே நேரத்தில் 25 வரை)", "analyze": "பதிவேற்றிய அனைத்து படங்களையும் பகுப்பாய்வு செய்",
        "min_area": "குறைந்தபட்ச பொருள் பரப்பளவு", "max_area": "அதிகபட்ச பொருள் பரப்பளவு", "blur": "சத்தக் குறைப்பு மங்கல்", "contrast": "துகள் / பின்னணி வேறுபாடு", "dark_light": "ஒளி பின்னணியில் கருமையான துகள்", "light_dark": "இருண்ட பின்னணியில் ஒளியான துகள்",
        "summary": "ஆய்வு சுருக்கம்", "count": "சந்தேகத்திற்குரிய பொருட்கள்", "class_chart": "துகள் வடிவ வகை விளக்கப்படம்", "map": "மாதிரி இட வரைபடம்", "pdf": "தொழில்முறை PDF உருவாக்கி வரலாற்றில் சேமி", "docs": "இலக்கியம், அறிக்கை அல்லது குறிப்புகளைப் பதிவேற்றவும்", "docs_help": "PDF, DOCX, TXT மற்றும் Markdown ஆதரிக்கப்படும்.",
        "extract": "பதிவேற்றிய ஆவணங்களைப் படி", "ask": "இலக்கிய உதவியாளரிடம் கேள்", "question": "உங்கள் ஆராய்ச்சி கேள்வி", "ai_analyse": "ஆஃப்லைன் ஆராய்ச்சி விளக்கத்தை உருவாக்கு", "history": "சேமித்த பகுப்பாய்வு வரலாறு", "download": "PDF அறிக்கையைப் பதிவிறக்கு",
        "polymer_warning": "காட்சித் தோற்றத்தால் பாலிமரை உறுதிப்படுத்த முடியாது. FTIR, Raman அல்லது சரிபார்க்கப்பட்ட வேதியியல் முறையைப் பயன்படுத்தவும்.", "parent_warning": "மூலப் பொருள் / தயாரிப்பு பற்றிய குறிப்பு வடிவம் மற்றும் சூழலை அடிப்படையாகக் கொண்ட தற்காலிக ஊகம் மட்டுமே.",
    },
    "te": {
        "title": "మైక్రోప్లాస్టిక్ పరిశోధన మరియు చిత్ర విశ్లేషణ ప్రయోగశాల", "subtitle": "బహుళ చిత్రాల పరిశీలన, సాహిత్య ఆధారిత వివరణ మరియు పరిశోధన నివేదిక",
        "tab_analyse": "చిత్ర విశ్లేషణ", "tab_literature": "సాహిత్యం మరియు పరిశోధన", "tab_history": "చరిత్ర మరియు రికార్డులు", "language": "వెబ్‌సైట్ మరియు నివేదిక భాష",
        "project": "ప్రాజెక్ట్ వివరాలు", "project_title": "అధ్యయన శీర్షిక", "researcher": "పరిశోధకుడు / విద్యార్థి", "institution": "సంస్థ", "department": "విభాగం", "guide": "ప్రాజెక్ట్ గైడ్", "sample_id": "నమూనా / బ్యాచ్ ID",
        "river": "నది / జల వనరు", "location": "నమూనా సేకరణ స్థలం", "district": "జిల్లా", "state": "రాష్ట్రం", "collection_date": "సేకరణ తేదీ", "collection_time": "సేకరణ సమయం", "volume": "నీటి నమూనా పరిమాణం", "filter": "ఫిల్టర్ రంధ్ర పరిమాణం",
        "magnification": "మైక్రోస్కోప్ మాగ్నిఫికేషన్", "calibration": "కాలిబ్రేషన్ (µm / పిక్సెల్)", "latitude": "అక్షాంశం", "longitude": "రేఖాంశం", "method": "నమూనా తయారీ మరియు ఇమేజింగ్ విధానం", "confirmation": "రసాయన నిర్ధారణ స్థితి", "notes": "అదనపు పరిశీలనలు",
        "upload_images": "మైక్రోస్కోప్ చిత్రాలను అప్‌లోడ్ చేయండి (ఒకేసారి 25 వరకు)", "analyze": "అప్‌లోడ్ చేసిన అన్ని చిత్రాలను విశ్లేషించండి", "min_area": "కనిష్ట వస్తువు విస్తీర్ణం", "max_area": "గరిష్ట వస్తువు విస్తీర్ణం", "blur": "శబ్ద తగ్గింపు బ్లర్", "contrast": "కణం / నేపథ్య వ్యత్యాసం",
        "dark_light": "లేత నేపథ్యంపై ముదురు కణాలు", "light_dark": "ముదురు నేపథ్యంపై లేత కణాలు", "summary": "పరిశీలన సారాంశం", "count": "అనుమానిత వస్తువులు", "class_chart": "కణ ఆకృతి వర్గ చార్ట్", "map": "నమూనా స్థల మ్యాప్", "pdf": "వృత్తిపరమైన PDF రూపొందించి చరిత్రలో సేవ్ చేయండి",
        "docs": "సాహిత్యం, నివేదికలు లేదా గమనికలను అప్‌లోడ్ చేయండి", "docs_help": "PDF, DOCX, TXT మరియు Markdown మద్దతు ఉన్నాయి.", "extract": "అప్‌లోడ్ చేసిన పత్రాలను చదవండి", "ask": "సాహిత్య సహాయకుడిని అడగండి", "question": "మీ పరిశోధన ప్రశ్న", "ai_analyse": "ఆఫ్‌లైన్ పరిశోధన వివరణను రూపొందించండి", "history": "సేవ్ చేసిన విశ్లేషణ చరిత్ర", "download": "PDF నివేదికను డౌన్‌లోడ్ చేయండి",
        "polymer_warning": "కనిపించే రూపం ఆధారంగా పాలిమర్‌ను నిర్ధారించలేము. FTIR, Raman లేదా ధృవీకరించిన రసాయన పద్ధతిని ఉపయోగించండి.", "parent_warning": "మూల ఉత్పత్తి / మూల పదార్థం అనేది ఆకారం మరియు సందర్భం ఆధారంగా తాత్కాలిక అంచనా మాత్రమే.",
    },
    "ml": {
        "title": "മൈക്രോപ്ലാസ്റ്റിക് ഗവേഷണവും ചിത്ര വിശകലന ലബോറട്ടറിയും", "subtitle": "ഒന്നിലധികം ചിത്രങ്ങളുടെ പരിശോധന, സാഹിത്യാധിഷ്ഠിത വ്യാഖ്യാനം, ഗവേഷണ റിപ്പോർട്ട്",
        "tab_analyse": "ചിത്ര വിശകലനം", "tab_literature": "സാഹിത്യവും ഗവേഷണവും", "tab_history": "ചരിത്രവും രേഖകളും", "language": "വെബ്‌സൈറ്റിന്റെയും റിപ്പോർട്ടിന്റെയും ഭാഷ",
        "project": "പദ്ധതി വിവരങ്ങൾ", "project_title": "പഠന ശീർഷകം", "researcher": "ഗവേഷകൻ / വിദ്യാർത്ഥി", "institution": "സ്ഥാപനം", "department": "വിഭാഗം", "guide": "പദ്ധതി ഗൈഡ്", "sample_id": "സാമ്പിൾ / ബാച്ച് ID",
        "river": "നദി / ജലാശയം", "location": "സാമ്പിൾ ശേഖരണ സ്ഥലം", "district": "ജില്ല", "state": "സംസ്ഥാനം", "collection_date": "ശേഖരണ തീയതി", "collection_time": "ശേഖരണ സമയം", "volume": "ജല സാമ്പിൾ അളവ്", "filter": "ഫിൽട്ടർ പോർ വലുപ്പം", "magnification": "മൈക്രോസ്കോപ്പ് മാഗ്നിഫിക്കേഷൻ",
        "calibration": "കാലിബ്രേഷൻ (µm / പിക്സൽ)", "latitude": "അക്ഷാംശം", "longitude": "രേഖാംശം", "method": "സാമ്പിൾ തയ്യാറാക്കൽ, ഇമേജിംഗ് രീതി", "confirmation": "രാസ സ്ഥിരീകരണ നില", "notes": "കൂടുതൽ നിരീക്ഷണങ്ങൾ", "upload_images": "മൈക്രോസ്കോപ്പ് ചിത്രങ്ങൾ അപ്‌ലോഡ് ചെയ്യുക (ഒരിക്കൽ 25 വരെ)",
        "analyze": "അപ്‌ലോഡ് ചെയ്ത എല്ലാ ചിത്രങ്ങളും വിശകലനം ചെയ്യുക", "min_area": "കുറഞ്ഞ വസ്തു വിസ്തീർണം", "max_area": "പരമാവധി വസ്തു വിസ്തീർണം", "blur": "ശബ്ദ കുറയ്ക്കൽ ബ്ലർ", "contrast": "കണം / പശ്ചാത്തല വ്യത്യാസം", "dark_light": "ഇളം പശ്ചാത്തലത്തിലെ ഇരുണ്ട കണങ്ങൾ", "light_dark": "ഇരുണ്ട പശ്ചാത്തലത്തിലെ ഇളം കണങ്ങൾ",
        "summary": "പരിശോധന സംഗ്രഹം", "count": "സംശയിക്കുന്ന വസ്തുക്കൾ", "class_chart": "കണങ്ങളുടെ രൂപ വിഭാഗ ചാർട്ട്", "map": "സാമ്പിൾ സ്ഥല മാപ്പ്", "pdf": "പ്രൊഫഷണൽ PDF സൃഷ്ടിച്ച് ചരിത്രത്തിൽ സൂക്ഷിക്കുക", "docs": "സാഹിത്യം, റിപ്പോർട്ടുകൾ അല്ലെങ്കിൽ കുറിപ്പുകൾ അപ്‌ലോഡ് ചെയ്യുക", "docs_help": "PDF, DOCX, TXT, Markdown പിന്തുണയ്ക്കുന്നു.",
        "extract": "അപ്‌ലോഡ് ചെയ്ത രേഖകൾ വായിക്കുക", "ask": "സാഹിത്യ സഹായിയോട് ചോദിക്കുക", "question": "നിങ്ങളുടെ ഗവേഷണ ചോദ്യം", "ai_analyse": "ഓഫ്‌ലൈൻ ഗവേഷണ വ്യാഖ്യാനം സൃഷ്ടിക്കുക", "history": "സൂക്ഷിച്ച വിശകലന ചരിത്രം", "download": "PDF റിപ്പോർട്ട് ഡൗൺലോഡ് ചെയ്യുക",
        "polymer_warning": "കാഴ്ചയിൽ നിന്നുമാത്രം പോളിമർ സ്ഥിരീകരിക്കാനാവില്ല. FTIR, Raman അല്ലെങ്കിൽ സാധൂകരിച്ച രാസപരിശോധന ഉപയോഗിക്കുക.", "parent_warning": "മൂല ഉൽപ്പന്നം / ഉറവിടം രൂപവും സാഹചര്യവും അടിസ്ഥാനമാക്കിയ താൽക്കാലിക അനുമാനം മാത്രമാണ്.",
    }
}

LANG_REPORT = {
    "en": ["MICROPLASTIC SCREENING REPORT", "Executive summary", "Project and sampling details", "Image analysis methodology", "Particle classification", "Particle count chart", "Sampling location map", "Microscope image evidence", "Particle-level measurements", "Parent product/source hypotheses", "Literature evidence", "Offline research interpretation", "Discussion and recommendations", "Scientific limitations", "Prepared by", "Reviewed by"],
    "kn": ["ಮೈಕ್ರೋಪ್ಲಾಸ್ಟಿಕ್ ಪರಿಶೀಲನಾ ವರದಿ", "ಕಾರ್ಯಸಾರಾಂಶ", "ಯೋಜನೆ ಮತ್ತು ಮಾದರಿ ವಿವರಗಳು", "ಚಿತ್ರ ವಿಶ್ಲೇಷಣಾ ವಿಧಾನ", "ಕಣಗಳ ವರ್ಗೀಕರಣ", "ಕಣಗಳ ಎಣಿಕೆ ಚಾರ್ಟ್", "ಮಾದರಿ ಸ್ಥಳ ನಕ್ಷೆ", "ಸೂಕ್ಷ್ಮದರ್ಶಕ ಚಿತ್ರ ಸಾಕ್ಷ್ಯ", "ಕಣ ಮಟ್ಟದ ಅಳತೆಗಳು", "ಮೂಲ ಉತ್ಪನ್ನ / ಮೂಲದ ಊಹೆಗಳು", "ಸಾಹಿತ್ಯ ಸಾಕ್ಷ್ಯ", "ಆಫ್‌ಲೈನ್ ಸಂಶೋಧನಾ ವಿವರಣೆ", "ಚರ್ಚೆ ಮತ್ತು ಶಿಫಾರಸುಗಳು", "ವೈಜ್ಞಾನಿಕ ಮಿತಿಗಳು", "ಸಿದ್ಧಪಡಿಸಿದವರು", "ಪರಿಶೀಲಿಸಿದವರು"],
    "hi": ["माइक्रोप्लास्टिक स्क्रीनिंग रिपोर्ट", "कार्यकारी सारांश", "परियोजना और नमूना विवरण", "छवि विश्लेषण पद्धति", "कण वर्गीकरण", "कण गणना चार्ट", "नमूना स्थान मानचित्र", "सूक्ष्मदर्शी छवि साक्ष्य", "कण-स्तरीय माप", "मूल उत्पाद / स्रोत परिकल्पनाएँ", "साहित्य साक्ष्य", "ऑफ़लाइन शोध व्याख्या", "चर्चा और सुझाव", "वैज्ञानिक सीमाएँ", "तैयार किया", "समीक्षा की"],
    "ta": ["மைக்ரோபிளாஸ்டிக் ஆய்வு அறிக்கை", "சுருக்கம்", "திட்டம் மற்றும் மாதிரி விவரங்கள்", "படப் பகுப்பாய்வு முறை", "துகள் வகைப்பாடு", "துகள் எண்ணிக்கை விளக்கப்படம்", "மாதிரி இட வரைபடம்", "நுண்ணோக்கி பட ஆதாரம்", "துகள் அளவீடுகள்", "மூல தயாரிப்பு / மூலக் கருதுகோள்கள்", "இலக்கிய ஆதாரம்", "ஆஃப்லைன் ஆராய்ச்சி விளக்கம்", "விவாதம் மற்றும் பரிந்துரைகள்", "அறிவியல் வரம்புகள்", "தயாரித்தவர்", "மதிப்பாய்வு செய்தவர்"],
    "te": ["మైక్రోప్లాస్టిక్ స్క్రీనింగ్ నివేదిక", "సారాంశం", "ప్రాజెక్ట్ మరియు నమూనా వివరాలు", "చిత్ర విశ్లేషణ పద్ధతి", "కణ వర్గీకరణ", "కణాల సంఖ్య చార్ట్", "నమూనా స్థల మ్యాప్", "మైక్రోస్కోప్ చిత్ర ఆధారాలు", "కణ స్థాయి కొలతలు", "మూల ఉత్పత్తి / మూల అంచనాలు", "సాహిత్య ఆధారాలు", "ఆఫ్‌లైన్ పరిశోధన వివరణ", "చర్చ మరియు సిఫార్సులు", "శాస్త్రీయ పరిమితులు", "తయారుచేసినవారు", "సమీక్షించినవారు"],
    "ml": ["മൈക്രോപ്ലാസ്റ്റിക് സ്ക്രീനിംഗ് റിപ്പോർട്ട്", "സംഗ്രഹം", "പദ്ധതിയും സാമ്പിൾ വിവരങ്ങളും", "ചിത്ര വിശകലന രീതി", "കണ വർഗ്ഗീകരണം", "കണങ്ങളുടെ എണ്ണം ചാർട്ട്", "സാമ്പിൾ സ്ഥല മാപ്പ്", "മൈക്രോസ്കോപ്പ് ചിത്ര തെളിവ്", "കണതല അളവുകൾ", "മൂല ഉൽപ്പന്നം / ഉറവിട അനുമാനങ്ങൾ", "സാഹിത്യ തെളിവ്", "ഓഫ്‌ലൈൻ ഗവേഷണ വ്യാഖ്യാനം", "ചർച്ചയും ശുപാർശകളും", "ശാസ്ത്രീയ പരിമിതികൾ", "തയ്യാറാക്കിയത്", "പരിശോധിച്ചത്"]
}

# Parent-source hypotheses describe likely precursor products, not polymer chemistry.
MORPHOLOGY_GUIDANCE = {
    "Fibre-like": {
        "properties": "Elongated, narrow, thread-like object; high length-to-width ratio.",
        "parent": "Possible textile fibre, synthetic thread, rope, fishing net or fishing line.",
        "sources": "Textile shedding, laundering, fishing gear wear or synthetic ropes.",
        "causes": "Mechanical abrasion, washing, weathering and loss of fishing gear.",
        "solutions": "Use washing-machine microfibre filters, improve wastewater treatment, maintain fishing gear and prevent net loss."
    },
    "Film-like": {
        "properties": "Thin, flat or sheet-like object; may fold, curl or overlap.",
        "parent": "Possible flexible packaging, plastic bag, wrapper or agricultural mulch film.",
        "sources": "Flexible packaging, bags, wrappers and agricultural films.",
        "causes": "UV exposure, tearing, abrasion and weathering of thin plastic sheets.",
        "solutions": "Reduce single-use films, use reusable alternatives, collect agricultural films and prevent litter entering drains."
    },
    "Bead/pellet-like": {
        "properties": "Rounded or approximately circular object, sometimes with uniform dimensions.",
        "parent": "Possible industrial resin pellet or manufactured microsphere; exact product cannot be inferred visually.",
        "sources": "Plastic resin handling, industrial pellet loss or products containing manufactured particles.",
        "causes": "Spillage during production, handling and transport, or release from products.",
        "solutions": "Contain pellets at factories and during transport, install drain screens and prevent spills."
    },
    "Porous/foam-like": {
        "properties": "Irregular porous appearance or multiple cavities; image artefacts can mimic pores.",
        "parent": "Possible expanded or extruded foam packaging; requires manual confirmation.",
        "sources": "Protective packaging, disposable foam containers and insulation materials.",
        "causes": "Fragmentation, abrasion and environmental weathering.",
        "solutions": "Collect foam separately, prevent fragmentation, use reusable packaging and improve waste management."
    },
    "Fragment-like": {
        "properties": "Irregular, compact particle with broken or angular edges.",
        "parent": "Possible fragment of a rigid consumer product, bottle, container, pipe or packaging; exact parent item is unknown.",
        "sources": "Weathering and breakage of plastic bottles, containers, pipes or household items.",
        "causes": "UV exposure, thermal ageing, abrasion and mechanical breakage.",
        "solutions": "Prevent littering, improve waste collection, reuse and recycle products, and clean riverbanks."
    },
    "Uncertain / other": {
        "properties": "Shape does not clearly match the simple morphology rules.",
        "parent": "Parent product/source cannot be suggested reliably from this image.",
        "sources": "Could be plastic, natural material, mineral, biological material or imaging artefact.",
        "causes": "Not determined from visual screening.",
        "solutions": "Review microscopy, use contamination controls and confirm polymer identity using a validated chemical method."
    }
}

# Practical solution plans. Costs are indicative planning ranges in INR, not quotations.
SOLUTION_PLANS = {
    "Fibre-like": {
        "objective": "Reduce release of synthetic fibres from laundering, textiles and fishing gear.",
        "actions": [
            ("Source control", "Identify likely fibre-release activities; promote durable textiles, careful washing and repair/maintenance of synthetic nets and ropes."),
            ("Laundry capture pilot", "Fit a commercially available washing-machine microfibre filter or capture device; follow its manufacturer installation and cleaning instructions; collect captured lint for controlled disposal."),
            ("Wastewater pathway", "Discuss screening, primary/secondary treatment and tertiary filtration options with the local wastewater-treatment operator; evaluate captured sludge/residuals so fibres are not simply shifted to land."),
            ("Field verification", "Compare influent/effluent or upstream/downstream samples using the same volume, filtration and contamination-control protocol.")
        ],
        "equipment": "Microfibre filter/capture unit; suitable mesh/filter papers; glass sampling bottles; stainless-steel forceps; microscope; PPE; field blanks and procedural blanks.",
        "cost": "Pilot filter: approximately ₹1,500–₹8,000 per household/device; sampling and microscopy consumables: approximately ₹2,000–₹10,000 per small study. Confirm current local prices.",
        "measure": "Record captured lint mass/count where feasible; compare suspected-fibre counts per litre before and after intervention; confirm polymer identity on a subset using FTIR/Raman."
    },
    "Film-like": {
        "objective": "Prevent thin packaging and agricultural films from fragmenting and entering drains or rivers.",
        "actions": [
            ("Reduce at source", "Replace avoidable single-use bags/wrappers with durable reusable options where practical."),
            ("Collection", "Provide segregated collection for flexible packaging and agricultural mulch film; keep collected material dry and prevent wind dispersal."),
            ("Drain interception", "Use maintainable litter screens or traps at suitable drain locations only with approval, safe overflow capacity and routine removal; never obstruct flood flows."),
            ("Community monitoring", "Map litter hotspots and document collection frequency and mass removed.")
        ],
        "equipment": "Segregated bins/sacks; weighing scale; gloves and litter-picking tools; approved drain screen/trap where suitable; PPE; sampling bottles and filters for monitoring.",
        "cost": "Community collection kit: approximately ₹2,000–₹10,000; small approved drain-interception pilot: approximately ₹10,000–₹50,000+ depending on civil works and maintenance. Obtain site-specific quotations.",
        "measure": "Track flexible-plastic mass collected, drain blockage/maintenance events and standardized suspected-film counts upstream/downstream."
    },
    "Bead/pellet-like": {
        "objective": "Prevent loss of industrial resin pellets and other small manufactured particles during storage, handling and transport.",
        "actions": [
            ("Containment", "Use closed, labelled containers and covered transfer points; inspect loading/unloading areas for spills."),
            ("Spill response", "Keep dry cleanup equipment available; collect pellets promptly by vacuum/sweeping methods appropriate to site safety; do not wash pellets into drains."),
            ("Drain protection", "Install and maintain suitable catch baskets or screens at facility drains after hydraulic and safety review."),
            ("Audit", "Maintain a pellet-loss checklist and record spills, recovered quantities and corrective actions.")
        ],
        "equipment": "Covered storage bins; sealed bags; industrial vacuum suitable for site conditions; drain catch baskets/screens; inspection checklist; PPE.",
        "cost": "Small facility containment and spill kit: approximately ₹5,000–₹25,000; drain modifications can be ₹10,000–₹75,000+ depending on layout. Obtain engineering/site quotations.",
        "measure": "Record spill incidents, pellet recovery mass and drain inspections; sample nearby drains before/after controls using blanks."
    },
    "Porous/foam-like": {
        "objective": "Prevent foam packaging from breaking into small fragments and escaping waste collection.",
        "actions": [
            ("Separate collection", "Keep foam packaging in a dedicated, covered collection stream and avoid crushing or uncontrolled outdoor storage."),
            ("Reuse/recycling", "Return clean packaging to suppliers or authorized recyclers where accepted; verify local acceptance before transport."),
            ("Containment", "Use covered cages/bags and inspect handling areas after windy weather."),
            ("Riverbank prevention", "Remove litter safely through organized cleanups and dispose of it through authorized waste channels.")
        ],
        "equipment": "Covered sacks/cages; collection bins; weighing scale; gloves, litter tongs and PPE; microscope and filters for monitoring.",
        "cost": "Covered collection setup: approximately ₹3,000–₹15,000; transport/recycling charges vary by distance and recycler. Confirm local rates.",
        "measure": "Track foam mass collected, visible litter at fixed survey points and standardized suspected foam-like particles in water samples."
    },
    "Fragment-like": {
        "objective": "Reduce fragmentation and transport of rigid plastic items from land and riverbank waste.",
        "actions": [
            ("Waste prevention", "Improve household/community segregation and ensure reliable collection of bottles, containers and rigid plastic waste."),
            ("Hotspot control", "Identify dumping and litter hotspots; provide covered bins and scheduled collection."),
            ("Riverbank action", "Conduct repeat cleanups with safe handling and authorized disposal; record mass and item categories."),
            ("Upstream controls", "Work with local bodies and waste handlers to prevent waste from entering stormwater drains.")
        ],
        "equipment": "Covered bins; collection sacks; weighing scale; litter tongs; gloves, boots and high-visibility PPE; sampling bottles and filters.",
        "cost": "Small community cleanup and segregation kit: approximately ₹3,000–₹20,000; bins and recurring collection costs depend on quantity and local service.",
        "measure": "Record plastic waste mass/items removed per site and date; compare standardized water-sample screening counts over repeated sampling rounds."
    },
    "Uncertain / other": {
        "objective": "Avoid acting on an uncertain visual classification until the object is reviewed and characterized.",
        "actions": [
            ("Review", "Recheck focus, illumination, threshold direction and segmentation against the original image."),
            ("Contamination control", "Use covered glassware where suitable, clean tools, procedural blanks and suitable clothing; document blank results."),
            ("Confirm", "Use expert microscopy and FTIR, Raman or another validated method before classifying the object as plastic."),
            ("Then select controls", "Choose source-specific prevention only after the material and likely pathway are supported by evidence.")
        ],
        "equipment": "Clean glassware; metal forceps; filter apparatus; blank filters; microscope; PPE; access to FTIR/Raman or a qualified analytical laboratory.",
        "cost": "Basic clean sampling consumables: approximately ₹2,000–₹10,000 per small study; chemical identification costs are laboratory-specific and must be requested from the facility.",
        "measure": "Report blank-corrected observations where the method supports it, and document the chemical confirmation method and quality controls."
    }
}

# -----------------------------
# App configuration and style
# -----------------------------
st.set_page_config(page_title="Microplastic Research Lab", page_icon="🔬", layout="wide")

st.markdown("""
<style>
:root { --navy:#10243A; --blue:#176B87; --teal:#2A9D8F; --paper:#F4F8FB; }
.stApp {
  background:
    radial-gradient(circle at 8% 6%, rgba(42,157,143,.11), transparent 23%),
    radial-gradient(circle at 92% 18%, rgba(23,107,135,.10), transparent 25%),
    linear-gradient(135deg, #F7FAFC 0%, #EEF4F7 52%, #F8FBFD 100%);
}
[data-testid="stHeader"] { background: rgba(255,255,255,.75); }
.block-container { max-width: 1450px; padding-top: 1.4rem; }
.lab-hero { border-radius:18px; padding:24px 28px; color:white;
  background:linear-gradient(120deg,#10243A 0%,#176B87 62%,#2A9D8F 100%);
  box-shadow:0 8px 28px rgba(16,36,58,.16); margin-bottom:18px; }
.lab-hero h1 { color:white; font-size:clamp(1.45rem,3vw,2.35rem); margin:0 0 8px 0; }
.lab-hero p { color:#EAF5F8; margin:0; font-size:1rem; }
.lab-note { background:#EAF3F7; border-left:4px solid #176B87; padding:12px 16px; border-radius:8px; }
div[data-testid="stMetric"] { background:rgba(255,255,255,.78); border:1px solid #DDE8EE; padding:12px; border-radius:12px; }
.stButton button[kind="primary"] { background:linear-gradient(90deg,#176B87,#2A9D8F); border:0; }
</style>
""", unsafe_allow_html=True)

# -----------------------------
# Utilities
# -----------------------------
def tr(key: str, lang: str) -> str:
    return TRANSLATIONS.get(lang, TRANSLATIONS["en"]).get(key, TRANSLATIONS["en"].get(key, key))


def get_secret(name: str, default: str = "") -> str:
    value = os.getenv(name, "")
    try:
        if not value and name in st.secrets:
            value = str(st.secrets[name])
    except Exception:
        pass
    return value or default


def safe_filename(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    return clean[:100] or "upload"


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS analyses (
                record_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                batch_id TEXT,
                study_title TEXT,
                sample_id TEXT,
                location TEXT,
                latitude REAL,
                longitude REAL,
                image_count INTEGER,
                particle_count INTEGER,
                metadata_json TEXT,
                results_json TEXT,
                literature_json TEXT,
                research_summary TEXT,
                report_pdf BLOB
            )
        """)
        con.commit()


def get_supabase_client():
    url = get_secret("SUPABASE_URL")
    key = get_secret("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        return None
    try:
        from supabase import create_client
        return create_client(url, key)
    except Exception as exc:
        st.warning(f"Supabase configuration found but connection could not be created: {exc}")
        return None




def validate_coordinates(lat: Any, lon: Any) -> tuple[float | None, float | None]:
    try:
        lat_f, lon_f = float(lat), float(lon)
        if -90 <= lat_f <= 90 and -180 <= lon_f <= 180:
            return lat_f, lon_f
    except Exception:
        pass
    return None, None


def google_maps_urls(lat: float, lon: float) -> tuple[str, str]:
    """Return a normal Google Maps URL and an embeddable map URL."""
    location = f"{lat:.6f},{lon:.6f}"
    return (
        f"https://www.google.com/maps?q={location}&z=11",
        f"https://www.google.com/maps?q={location}&z=11&output=embed",
    )

# -----------------------------
# Image processing and morphology screening
# -----------------------------
def classify_contour(contour: np.ndarray) -> tuple[str, dict[str, Any]]:
    area = float(cv2.contourArea(contour))
    perimeter = float(cv2.arcLength(contour, True))
    x, y, w, h = cv2.boundingRect(contour)
    long_side = max(w, h)
    short_side = max(1, min(w, h))
    aspect = long_side / short_side
    circularity = (4 * np.pi * area) / (perimeter * perimeter) if perimeter > 0 else 0.0
    hull = cv2.convexHull(contour)
    hull_area = float(cv2.contourArea(hull))
    solidity = area / hull_area if hull_area > 0 else 0.0
    extent = area / max(1, w * h)

    if aspect >= 3.2:
        label = "Fibre-like"
    elif circularity >= 0.72 and aspect <= 1.55:
        label = "Bead/pellet-like"
    elif solidity < 0.52 and extent < 0.60:
        label = "Porous/foam-like"
    elif aspect >= 1.65 and solidity >= 0.78 and extent < 0.75:
        label = "Film-like"
    elif area > 0:
        label = "Fragment-like"
    else:
        label = "Uncertain / other"

    features = {
        "x_px": int(x), "y_px": int(y), "width_px": int(w), "height_px": int(h),
        "area_px2": round(area, 2), "aspect_ratio": round(float(aspect), 2),
        "circularity": round(float(circularity), 3), "solidity": round(float(solidity), 3),
        "extent": round(float(extent), 3),
    }
    return label, features


def analyze_image(rgb: np.ndarray, threshold_mode: str, min_area: int, max_area: int, blur_size: int, calibration: float | None) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blur_size = max(1, int(blur_size))
    if blur_size % 2 == 0:
        blur_size += 1
    blurred = cv2.GaussianBlur(gray, (blur_size, blur_size), 0)

    if threshold_mode == "Dark particles on light background":
        _, mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    else:
        _, mask = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    annotated = bgr.copy()
    detections: list[dict[str, Any]] = []

    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < min_area or area > max_area:
            continue
        label, features = classify_contour(contour)
        source = MORPHOLOGY_GUIDANCE[label]
        particle_no = len(detections) + 1
        detected = {
            "particle_no": particle_no,
            "filename": "",
            "morphology": label,
            "possible_parent_product_hypothesis": source["parent"],
            "polymer_identity": "Not determined by optical image screening; FTIR/Raman confirmation required.",
            **features,
        }
        detections.append(detected)
        x, y, w, h = features["x_px"], features["y_px"], features["width_px"], features["height_px"]
        cv2.rectangle(annotated, (x, y), (x + w, y + h), (0, 190, 90), 2)
        cv2.putText(annotated, f"{particle_no}: {label}", (x, max(15, y - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (20, 40, 230), 1, cv2.LINE_AA)

    annotated_rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)
    mask_rgb = cv2.cvtColor(mask, cv2.COLOR_GRAY2RGB)
    if calibration and calibration > 0:
        for item in detections:
            item["width_um"] = round(item["width_px"] * calibration, 2)
            item["height_um"] = round(item["height_px"] * calibration, 2)
            item["area_um2"] = round(item["area_px2"] * calibration * calibration, 2)
    else:
        for item in detections:
            item["width_um"] = None
            item["height_um"] = None
            item["area_um2"] = None
    return mask_rgb, annotated_rgb, detections

# -----------------------------
# Literature document ingestion and retrieval
# -----------------------------
def extract_document_bytes(name: str, data: bytes) -> list[dict[str, str]]:
    suffix = Path(name).suffix.lower()
    if len(data) > MAX_DOC_MB * 1024 * 1024:
        raise ValueError(f"{name} exceeds the {MAX_DOC_MB} MB per-document limit.")
    chunks: list[dict[str, str]] = []
    if suffix == ".pdf":
        if PdfReader is None:
            raise RuntimeError("Install pypdf to read PDF documents.")
        reader = PdfReader(io.BytesIO(data))
        for i, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                chunks.append({"source": name, "page": str(i), "text": text[:12000]})
    elif suffix == ".docx":
        if Document is None:
            raise RuntimeError("Install python-docx to read DOCX documents.")
        doc = Document(io.BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        for i in range(0, len(text), 7000):
            if text[i:i + 7000].strip():
                chunks.append({"source": name, "page": f"section {i // 7000 + 1}", "text": text[i:i + 7000]})
    elif suffix in {".txt", ".md", ".markdown"}:
        text = data.decode("utf-8", errors="replace")
        for i in range(0, len(text), 7000):
            if text[i:i + 7000].strip():
                chunks.append({"source": name, "page": f"section {i // 7000 + 1}", "text": text[i:i + 7000]})
    else:
        raise ValueError(f"Unsupported document format: {suffix}. Use PDF, DOCX, TXT or MD.")
    if not chunks:
        chunks.append({"source": name, "page": "unknown", "text": "No selectable text extracted. The file may be scanned or image-only; OCR is not included in this version."})
    return chunks


def extract_document(uploaded_file) -> list[dict[str, str]]:
    return extract_document_bytes(uploaded_file.name, uploaded_file.getvalue())


def trim_literature_chunks(
    chunks: list[dict[str, str]],
    max_chars: int,
) -> list[dict[str, str]]:
    """Balance the reference-text limit across distinct literature sources."""
    total_chars = sum(len(chunk["text"]) for chunk in chunks)
    if total_chars <= max_chars:
        return chunks

    grouped: list[list[dict[str, str]]] = []
    source_indexes: dict[str, int] = {}
    for chunk in chunks:
        source = chunk["source"]
        if source not in source_indexes:
            source_indexes[source] = len(grouped)
            grouped.append([])
        grouped[source_indexes[source]].append(chunk)

    trimmed: list[dict[str, str]] = []
    remaining_chars = max_chars
    for source_index, source_chunks in enumerate(grouped):
        remaining_sources = len(grouped) - source_index
        source_budget = max(1, remaining_chars // remaining_sources)
        source_remaining = source_budget

        for chunk in source_chunks:
            if source_remaining <= 0:
                break
            text_piece = chunk["text"][:source_remaining]
            if text_piece:
                trimmed.append({**chunk, "text": text_piece})
            source_remaining -= len(text_piece)

        used = source_budget - source_remaining
        remaining_chars -= used

    return trimmed


@st.cache_data(ttl="15m", show_spinner=False)
def load_bundled_literature() -> list[dict[str, str]]:
    """Load supported reference documents from the app's literature folder."""
    extracted: list[dict[str, str]] = []
    supported_suffixes = {".pdf", ".docx", ".txt", ".md", ".markdown"}

    for path in sorted(LITERATURE_DIR.iterdir()):
        if not path.is_file() or path.suffix.lower() not in supported_suffixes:
            continue
        try:
            extracted.extend(extract_document_bytes(path.name, path.read_bytes()))
        except Exception as exc:
            st.warning(f"Could not read bundled literature {path.name}: {exc}")

    return trim_literature_chunks(extracted, MAX_REFERENCE_CHARS)


def retrieve_relevant_chunks(chunks: list[dict[str, str]], query: str, limit: int = 8) -> list[dict[str, str]]:
    """Simple multilingual lexical retrieval over uploaded document chunks."""
    if not chunks:
        return []

    stop_words = {
        "the", "and", "for", "with", "from", "that", "this", "what", "which",
        "when", "where", "how", "why", "are", "was", "were", "into", "than",
        "then", "their", "there", "about", "based", "using", "give", "find",
    }

    def tokens(text: str) -> set[str]:
        return {
            token.casefold()
            for token in re.findall(r"[^\W_]{2,}", text, flags=re.UNICODE)
            if token.casefold() not in stop_words
        }

    query_words = tokens(query)
    if not query_words:
        return chunks[:limit]

    scored: list[tuple[float, int, dict[str, str]]] = []
    for index, chunk in enumerate(chunks):
        content_words = tokens(chunk.get("text", ""))
        overlap = len(query_words & content_words)
        if overlap:
            # Slightly favour chunks with a greater proportion of query terms.
            score = overlap / max(1, len(query_words))
            scored.append((score, -index, chunk))
    scored.sort(reverse=True, key=lambda row: (row[0], row[1]))
    return [row[2] for row in scored[:limit]] if scored else chunks[:min(limit, len(chunks))]


# -----------------------------
# Offline research recommendation engine (no API key/model required)
# -----------------------------

def build_batch_observation_summary(batch_results: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], Counter]:
    detections = [d for image_item in batch_results for d in image_item.get("detections", [])]
    counts = Counter(d.get("morphology", "Uncertain / other") for d in detections)
    image_summary = []
    for item in batch_results:
        image_summary.append({
            "filename": item.get("filename", "unnamed image"),
            "suspected_object_count": len(item.get("detections", [])),
            "morphology_counts": dict(Counter(d.get("morphology", "Uncertain / other") for d in item.get("detections", []))),
        })
    return detections, counts


def create_offline_interpretation(
    batch_results: list[dict[str, Any]],
    metadata: dict[str, Any],
    literature_chunks: list[dict[str, str]],
    language_name: str,
) -> str:
    """Deterministic evidence-aware recommendations; works without any API key or downloaded model."""
    detections, counts = build_batch_observation_summary(batch_results)
    total = len(detections)
    lines = [
        "## Offline research interpretation",
        f"**Interface/report language selected:** {language_name}",
        f"**Study:** {metadata.get('study_title') or 'Not provided'}",
        f"**Sample / batch:** {metadata.get('sample_id') or 'Not provided'}",
        f"**Sampling location:** {metadata.get('location') or metadata.get('river') or 'Not provided'}",
        f"**Images screened:** {len(batch_results)}",
        f"**Suspected particle-like objects:** {total}",
        "",
        "### 1. Image-screening summary",
        "The following are OpenCV morphology-screening observations, not chemically confirmed microplastics.",
    ]

    if not batch_results:
        lines.append("No analysed image batch is available yet. Upload and analyse microscope images to generate category-specific suggestions.")
    elif not detections:
        lines.append("No objects passed the current threshold and area filters. This does not prove that the sample contains no microplastics; check focus, contrast, threshold direction and minimum area.")

    for label, count in counts.most_common():
        guide = MORPHOLOGY_GUIDANCE.get(label, MORPHOLOGY_GUIDANCE["Uncertain / other"])
        share = (count / total * 100) if total else 0
        lines.extend([
            f"### 2. {label} — {count} object(s) ({share:.1f}%)",
            f"- **Observed morphology:** {guide['properties']}",
            f"- **Tentative parent-product category:** {guide['parent']}",
            f"- **Possible pathways:** {guide['sources']}",
            f"- **Plausible processes:** {guide['causes']}",
            f"- **Suggested prevention / management:** {guide['solutions']}",
            "- **Uncertainty:** appearance-based category only; natural fibres, minerals, organic matter and image artefacts can resemble plastic.",
        ])

    query = "microplastic river morphology particle source textile packaging foam pellet wastewater weathering prevention filtration sampling contamination"
    matched = retrieve_relevant_chunks(literature_chunks, query, limit=8)
    lines.extend(["### 3. Uploaded literature evidence", "The offline engine uses simple word-overlap retrieval; it does not independently verify the claims in a paper."])
    if matched:
        for chunk in matched:
            snippet = re.sub(r"\s+", " ", chunk.get("text", "")).strip()
            lines.append(f"- **[{chunk.get('source', 'Unknown source')}, {chunk.get('page', 'unknown page')}]** {snippet[:650]}{'…' if len(snippet) > 650 else ''}")
    else:
        lines.append("No readable literature excerpts are currently loaded. Upload PDF, DOCX, TXT or Markdown papers and press Read uploaded documents to include source excerpts.")

    lines.extend([
        "### 4. Practical research actions",
        "1. Manually inspect each labelled object against the original microscope image before counting it as a suspected plastic particle.",
        "2. Use procedural blanks and contamination-control practices during sampling, filtration and laboratory handling.",
        "3. Record the water volume filtered, filter pore size, microscope magnification and image calibration.",
        "4. Compare sites only when the sampling and analytical methods are consistent.",
        "5. Use FTIR, Raman spectroscopy or another validated chemical method to confirm polymer identity.",
        "6. Treat parent-product and source-pathway suggestions as hypotheses that need supporting field or laboratory evidence.",
        "### 5. Scientific limitations",
        "This is a deterministic rule-based recommendation engine, not a trained AI model. It cannot confirm plastic composition, exact parent objects, polymer types, toxicity or human-health outcomes. Literature excerpts are shown for review and should be checked in the original documents.",
    ])
    return "\n\n".join(lines)


def answer_offline_question(
    question: str,
    batch_results: list[dict[str, Any]],
    literature_chunks: list[dict[str, str]],
    language_name: str,
) -> str:
    relevant = retrieve_relevant_chunks(literature_chunks, question, limit=6)
    detections, counts = build_batch_observation_summary(batch_results)
    lines = [
        "## Offline research assistant response",
        f"**Question:** {question}",
        f"**Requested language:** {language_name}",
        f"**Current image observations:** {len(batch_results)} image(s), {len(detections)} suspected object(s), morphology counts: {dict(counts)}.",
        "",
        "### Relevant uploaded evidence",
    ]
    if relevant:
        for chunk in relevant:
            snippet = re.sub(r"\s+", " ", chunk.get("text", "")).strip()
            lines.append(f"- **[{chunk.get('source')}, {chunk.get('page')}]** {snippet[:1000]}{'…' if len(snippet) > 1000 else ''}")
    else:
        lines.append("No uploaded documents have been extracted. Upload relevant literature and click Read uploaded documents to retrieve evidence.")

    lines.extend(["", "### Available morphology-based guidance"])
    question_terms = set(re.findall(r"[^\W_]{3,}", question.casefold(), flags=re.UNICODE))
    matched_labels = []
    for label in counts:
        guide = MORPHOLOGY_GUIDANCE.get(label, MORPHOLOGY_GUIDANCE["Uncertain / other"])
        if not question_terms or any(term in (label + " " + guide["properties"] + " " + guide["sources"]).casefold() for term in question_terms):
            matched_labels.append(label)
    if not matched_labels:
        matched_labels = list(counts.keys())
    for label in matched_labels:
        guide = MORPHOLOGY_GUIDANCE.get(label, MORPHOLOGY_GUIDANCE["Uncertain / other"])
        lines.append(f"- **{label}:** possible parent category: {guide['parent']} Possible pathways: {guide['sources']} Prevention: {guide['solutions']}")

    lines.extend([
        "",
        "### Evidence and uncertainty note",
        "This offline assistant performs keyword retrieval and uses a fixed research-guidance table; it does not generate new scientific knowledge. Check the cited source pages. Parent-product categories are tentative hypotheses, and a morphology label is not proof of plastic. Use FTIR/Raman or another validated method for polymer confirmation.",
    ])
    return "\n".join(lines)


# -----------------------------
# Chart, map and PDF report
# -----------------------------
def _chart_font(size: int = 18):
    """Load a readable font for Pillow-generated fallback charts."""
    candidates = [
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def make_class_chart(all_detections: list[dict[str, Any]]) -> bytes:
    """Create a morphology count chart; works with or without matplotlib."""
    counts = Counter(d["morphology"] for d in all_detections)
    buf = io.BytesIO()

    if plt is not None:
        fig, ax = plt.subplots(figsize=(8, 4.2))
        if counts:
            labels, values = list(counts.keys()), list(counts.values())
            ax.bar(labels, values)
            ax.set_ylabel("Number of suspected objects")
            ax.set_title("Morphological screening counts")
            ax.tick_params(axis="x", rotation=22)
            ax.grid(axis="y", alpha=0.25)
        else:
            ax.text(0.5, 0.5, "No objects detected", ha="center", va="center")
            ax.set_axis_off()
        fig.tight_layout()
        fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
        plt.close(fig)
        return buf.getvalue()

    # Pillow fallback chart (no extra plotting package required).
    width, height = 1200, 620
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title_font = _chart_font(30)
    label_font = _chart_font(19)
    small_font = _chart_font(16)
    draw.text((55, 28), "Morphological screening counts", fill="#15344D", font=title_font)
    if not counts:
        draw.text((width // 2 - 105, height // 2), "No objects detected", fill="#536B7B", font=label_font)
    else:
        left, right, top, bottom = 100, width - 45, 115, height - 125
        draw.line((left, top, left, bottom), fill="#536B7B", width=3)
        draw.line((left, bottom, right, bottom), fill="#536B7B", width=3)
        max_value = max(counts.values()) or 1
        plot_height = bottom - top
        slots = len(counts)
        slot_width = (right - left) / max(slots, 1)
        bar_width = min(110, slot_width * 0.58)
        palette = ["#176B87", "#2A9D8F", "#4C78A8", "#E09F3E", "#7A6FA8", "#6C8E7F"]
        for index, (label, value) in enumerate(counts.items()):
            x_center = left + slot_width * (index + 0.5)
            bar_height = (value / max_value) * (plot_height - 45)
            x1, x2 = int(x_center - bar_width / 2), int(x_center + bar_width / 2)
            y1, y2 = int(bottom - bar_height), bottom
            draw.rounded_rectangle((x1, y1, x2, y2), radius=8, fill=palette[index % len(palette)])
            draw.text((x_center - 10, y1 - 30), str(value), fill="#15344D", font=label_font)
            short_label = label.replace("-like", "")[:16]
            bbox = draw.textbbox((0, 0), short_label, font=small_font)
            draw.text((x_center - (bbox[2] - bbox[0]) / 2, bottom + 18), short_label, fill="#263746", font=small_font)
        draw.text((left, height - 38), "Number of suspected objects", fill="#536B7B", font=small_font)
    image.save(buf, format="PNG")
    return buf.getvalue()


def make_map_image(metadata: dict[str, Any]) -> bytes | None:
    """Make a coordinate plot, not a geographic basemap."""
    lat, lon = validate_coordinates(metadata.get("latitude"), metadata.get("longitude"))
    if lat is None or lon is None:
        return None
    buf = io.BytesIO()
    if plt is not None:
        fig, ax = plt.subplots(figsize=(7, 4.5))
        ax.scatter([lon], [lat], s=95, marker="o")
        ax.annotate(str(metadata.get("location") or metadata.get("river") or "Sampling site"), (lon, lat), xytext=(7, 7), textcoords="offset points")
        ax.set_xlabel("Longitude")
        ax.set_ylabel("Latitude")
        ax.set_title("Sampling-site coordinate map")
        ax.grid(alpha=0.25)
        span = 0.025
        ax.set_xlim(lon - span, lon + span)
        ax.set_ylim(lat - span, lat + span)
        fig.tight_layout()
        fig.savefig(buf, format="png", dpi=160, bbox_inches="tight")
        plt.close(fig)
        return buf.getvalue()

    image = Image.new("RGB", (1100, 700), "white")
    draw = ImageDraw.Draw(image)
    title_font = _chart_font(28)
    body_font = _chart_font(20)
    small_font = _chart_font(16)
    draw.text((45, 30), "Sampling-site coordinate plot", fill="#15344D", font=title_font)
    left, top, right, bottom = 120, 130, 1000, 575
    for i in range(6):
        x = left + i * (right - left) / 5
        y = top + i * (bottom - top) / 5
        draw.line((x, top, x, bottom), fill="#DCE5EA", width=2)
        draw.line((left, y, right, y), fill="#DCE5EA", width=2)
    draw.rectangle((left, top, right, bottom), outline="#536B7B", width=3)
    draw.text((left, bottom + 25), f"Longitude: {lon:.6f}", fill="#263746", font=body_font)
    draw.text((left, bottom + 58), f"Latitude: {lat:.6f}", fill="#263746", font=body_font)
    draw.ellipse((right // 2 - 13, (top + bottom) // 2 - 13, right // 2 + 13, (top + bottom) // 2 + 13), fill="#D1495B", outline="#15344D", width=3)
    location_label = str(metadata.get("location") or metadata.get("river") or "Sampling site")
    draw.text((right // 2 + 24, (top + bottom) // 2 - 28), location_label[:55], fill="#15344D", font=body_font)
    draw.text((45, 650), "Coordinate plot based on user-entered GPS values; not a surveyed basemap.", fill="#536B7B", font=small_font if 'small_font' in locals() else body_font)
    image.save(buf, format="PNG")
    return buf.getvalue()


def register_report_font(uploaded_font_bytes: bytes | None = None, language_code: str = "en") -> tuple[str, str]:
    # Use Times New Roman for English where installed. Use script-capable Noto fonts for Indian-language PDFs.
    if not uploaded_font_bytes and language_code in {"kn", "hi", "ta", "te", "ml"}:
        script_fonts = {
            "kn": Path("/usr/share/fonts/truetype/noto/NotoSansKannada-Regular.ttf"),
            "hi": Path("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"),
            "ta": Path("/usr/share/fonts/truetype/noto/NotoSansTamil-Regular.ttf"),
            "te": Path("/usr/share/fonts/truetype/noto/NotoSansTelugu-Regular.ttf"),
            "ml": Path("/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf"),
        }
        script_path = script_fonts.get(language_code)
        if script_path and script_path.exists():
            try:
                pdfmetrics.registerFont(TTFont("RegionalScriptFont", str(script_path)))
                pdfmetrics.registerFontFamily("RegionalScriptFont", normal="RegionalScriptFont", bold="RegionalScriptFont", italic="RegionalScriptFont", boldItalic="RegionalScriptFont")
                return "RegionalScriptFont", "RegionalScriptFont"
            except Exception:
                pass
    candidates = [
        (Path("C:/Windows/Fonts/times.ttf"), Path("C:/Windows/Fonts/timesbd.ttf")),
        (Path("/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman.ttf"), Path("/usr/share/fonts/truetype/msttcorefonts/Times_New_Roman_Bold.ttf")),
        (Path("/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf"), Path("/usr/share/fonts/truetype/liberation2/LiberationSerif-Bold.ttf")),
        (Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"), Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf")),
    ]
    try:
        if uploaded_font_bytes:
            font_file = DATA_DIR / "user_report_font.ttf"
            font_file.write_bytes(uploaded_font_bytes)
            pdfmetrics.registerFont(TTFont("UserReportFont", str(font_file)))
            pdfmetrics.registerFontFamily("UserReportFont", normal="UserReportFont", bold="UserReportFont", italic="UserReportFont", boldItalic="UserReportFont")
            return "UserReportFont", "UserReportFont"
        for regular, bold in candidates:
            if regular.exists():
                pdfmetrics.registerFont(TTFont("ReportSerif", str(regular)))
                bold_name = "ReportSerif"
                if bold.exists():
                    pdfmetrics.registerFont(TTFont("ReportSerifBold", str(bold)))
                    bold_name = "ReportSerifBold"
                pdfmetrics.registerFontFamily("ReportSerif", normal="ReportSerif", bold=bold_name, italic="ReportSerif", boldItalic=bold_name)
                return "ReportSerif", bold_name
    except Exception:
        pass
    return "Times-Roman", "Times-Bold"


def create_pdf_report(metadata: dict[str, Any], batch_results: list[dict[str, Any]], literature: list[dict[str, str]], research_text: str, language_code: str, uploaded_font_bytes: bytes | None = None) -> bytes:
    normal_font, bold_font = register_report_font(uploaded_font_bytes, language_code)
    headings = LANG_REPORT.get(language_code, LANG_REPORT["en"])
    buf = io.BytesIO()
    report_id = "MP-" + datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:5].upper()
    total_detections = [d for item in batch_results for d in item["detections"]]
    total = len(total_detections)
    class_counts = Counter(d["morphology"] for d in total_detections)
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=17*mm, rightMargin=17*mm, topMargin=18*mm, bottomMargin=19*mm, title=headings[0], author=str(metadata.get("researcher", "Research team")))
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="CoverTitleMP", fontName=bold_font, fontSize=24, leading=29, alignment=TA_CENTER, textColor=colors.HexColor("#15344D"), spaceAfter=12))
    styles.add(ParagraphStyle(name="ProjectHeadingMP", fontName=bold_font, fontSize=22, leading=26, textColor=colors.HexColor("#15344D"), alignment=TA_CENTER, spaceAfter=8))
    styles.add(ParagraphStyle(name="ReportSubtitleMP", fontName=normal_font, fontSize=20, leading=24, textColor=colors.HexColor("#176B87"), alignment=TA_CENTER, spaceAfter=10))
    styles.add(ParagraphStyle(name="SectionMP", fontName=bold_font, fontSize=18, leading=22, textColor=colors.HexColor("#176B87"), spaceBefore=12, spaceAfter=8))
    styles.add(ParagraphStyle(name="SubMP", fontName=bold_font, fontSize=16, leading=19, textColor=colors.HexColor("#244D63"), spaceBefore=8, spaceAfter=5))
    styles.add(ParagraphStyle(name="MinorMP", fontName=bold_font, fontSize=14, leading=17, textColor=colors.HexColor("#244D63"), spaceBefore=6, spaceAfter=4))
    styles.add(ParagraphStyle(name="BodyMP", fontName=normal_font, fontSize=12, leading=16, textColor=colors.HexColor("#263746"), spaceAfter=5))
    styles.add(ParagraphStyle(name="SmallMP", fontName=normal_font, fontSize=12, leading=14, textColor=colors.HexColor("#263746")))
    styles.add(ParagraphStyle(name="CellMP", fontName=normal_font, fontSize=12, leading=14, textColor=colors.HexColor("#263746")))
    story: list[Any] = []

    def P(value: Any, style: str = "BodyMP") -> Paragraph:
        txt = "Not provided" if value is None or str(value).strip() == "" else str(value)
        return Paragraph(re.sub(r"\n", "<br/>", str(txt).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")), styles[style])

    def footer(canvas, document):
        canvas.saveState()
        w, h = A4
        canvas.setStrokeColor(colors.HexColor("#176B87"))
        canvas.setLineWidth(1.15)
        canvas.rect(9*mm, 9*mm, w-18*mm, h-18*mm, stroke=1, fill=0)
        canvas.setStrokeColor(colors.HexColor("#D7E4EA"))
        canvas.line(17*mm, 15*mm, w-17*mm, 15*mm)
        canvas.setFont(normal_font, 9)
        canvas.setFillColor(colors.HexColor("#536B7B"))
        canvas.drawString(17*mm, 10*mm, "Microplastic Research & Image Analysis")
        canvas.drawRightString(w-17*mm, 10*mm, f"{report_id}  |  Page {document.page}")
        canvas.restoreState()

    def pdf_image_from_bytes(data: bytes | None, max_w: float = 82*mm, max_h: float = 62*mm):
        if not data:
            return P("Image unavailable", "SmallMP")
        image = PDFImage(io.BytesIO(data))
        scale = min(max_w / image.imageWidth, max_h / image.imageHeight, 1.0)
        image.drawWidth = image.imageWidth * scale
        image.drawHeight = image.imageHeight * scale
        return image

    # Cover page
    story.append(Spacer(1, 24*mm))
    story.append(P(headings[0], "CoverTitleMP"))
    story.append(P("Environmental water research | Multi-image microscopy screening", "ReportSubtitleMP"))
    story.append(Spacer(1, 12*mm))
    cover_rows = [
        [P("Report ID", "CellMP"), P(report_id, "CellMP")],
        [P(headings[1], "CellMP"), P(f"{total} suspected particle-like objects", "CellMP")],
        [P(headings[2], "CellMP"), P(metadata.get("study_title", "Microplastic contamination study"), "CellMP")],
        [P("Researcher", "CellMP"), P(metadata.get("researcher"), "CellMP")],
        [P("Institution", "CellMP"), P(metadata.get("institution"), "CellMP")],
        [P("Sample / batch ID", "CellMP"), P(metadata.get("sample_id"), "CellMP")],
        [P("Sampling location", "CellMP"), P(metadata.get("location"), "CellMP")],
        [P("Report date", "CellMP"), P(datetime.now().strftime("%d-%m-%Y %H:%M"), "CellMP")],
    ]
    cover_table = Table(cover_rows, colWidths=[48*mm, 122*mm])
    cover_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (0,-1), colors.HexColor("#EAF2F6")),
        ("GRID", (0,0), (-1,-1), 0.55, colors.HexColor("#9DB3C1")),
        ("VALIGN", (0,0), (-1,-1), "TOP"), ("LEFTPADDING", (0,0), (-1,-1), 8),
        ("RIGHTPADDING", (0,0), (-1,-1), 8), ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
    ]))
    story.append(cover_table)
    story.append(Spacer(1, 15*mm))
    story.append(P("Scientific statement: this report presents image-based screening observations. Visual shape does not prove that an object is plastic or identify its polymer.", "BodyMP"))
    story.append(PageBreak())

    # 1 Executive summary
    story.append(P(f"1. {headings[1]}", "SectionMP"))
    summary = (f"The submitted batch contains {len(batch_results)} microscope image(s). The OpenCV screening pipeline identified {total} suspected particle-like objects across {len(class_counts)} morphological group(s). These are preliminary shape-based categories and require expert review and chemical confirmation where polymer identity is needed.")
    story.append(P(summary))
    info_rows = [[P("Indicator", "CellMP"), P("Result", "CellMP")],
                 [P("Images analysed", "CellMP"), P(str(len(batch_results)), "CellMP")],
                 [P("Suspected objects", "CellMP"), P(str(total), "CellMP")],
                 [P("Morphology groups", "CellMP"), P(str(len(class_counts)), "CellMP")],
                 [P("Chemical confirmation", "CellMP"), P(metadata.get("confirmation", "Not tested"), "CellMP")]]
    t = Table(info_rows, colWidths=[75*mm, 95*mm], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#15344D")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.45,colors.HexColor("#9DB3C1")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),7), ("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7)]))
    story.append(t)

    # 2 Project and sampling details
    story.append(P(f"2. {headings[2]}", "SectionMP"))
    meta_labels = [
        ("Study title", "study_title"), ("Researcher", "researcher"), ("Institution", "institution"),
        ("Department", "department"), ("Project guide", "guide"), ("Sample / batch ID", "sample_id"),
        ("River / water body", "river"), ("Sampling location", "location"), ("District", "district"),
        ("State", "state"), ("Collection date", "collection_date"), ("Collection time", "collection_time"),
        ("Water sample volume", "sample_volume"), ("Filter pore size", "filter_size"),
        ("Microscope magnification", "magnification"), ("Calibration (µm/pixel)", "calibration"),
        ("Latitude", "latitude"), ("Longitude", "longitude"),
        ("Preparation method", "method"), ("Additional observations", "notes")
    ]
    rows = [[P("Field", "CellMP"), P("Details", "CellMP")]]
    for label, key in meta_labels:
        rows.append([P(label, "CellMP"), P(metadata.get(key), "CellMP")])
    t = LongTable(rows, colWidths=[55*mm, 115*mm], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#15344D")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("BACKGROUND",(0,1),(0,-1),colors.HexColor("#EAF2F6")),("GRID",(0,0),(-1,-1),.4,colors.HexColor("#A9BCC7")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),7),("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]))
    story.append(t)

    # 3 Method
    story.append(P(f"3. {headings[3]}", "SectionMP"))
    story.append(P("Image-processing steps: RGB/grayscale conversion, Gaussian noise reduction, Otsu thresholding, morphological opening/closing, contour extraction, area filtering, bounding-box measurement and rule-based morphology grouping."))
    story.append(P(f"Threshold mode: {metadata.get('threshold_mode', 'Not recorded')} | Minimum area: {metadata.get('min_area', '—')} px² | Maximum area: {metadata.get('max_area', '—')} px² | Blur kernel: {metadata.get('blur_size', '—')}"))
    story.append(P("These are conventional computer-vision heuristics, not a trained or validated microplastic classifier."))

    # 4 classification counts and chart
    story.append(P(f"4. {headings[4]}", "SectionMP"))
    count_rows = [[P("Morphology", "CellMP"), P("Count", "CellMP"), P("Share", "CellMP")]]
    for label, count in class_counts.items():
        pct = count / total * 100 if total else 0
        count_rows.append([P(label, "CellMP"), P(str(count), "CellMP"), P(f"{pct:.1f}%", "CellMP")])
    t = Table(count_rows, colWidths=[80*mm, 40*mm, 50*mm], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#15344D")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.4,colors.HexColor("#A9BCC7")),("ALIGN",(1,1),(-1,-1),"CENTER"),("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7)]))
    story.append(t)
    story.append(P(headings[5], "SubMP"))
    story.append(pdf_image_from_bytes(make_class_chart(total_detections), 165*mm, 82*mm))

    # 5 Map
    story.append(P(f"5. {headings[6]}", "SectionMP"))
    map_bytes = make_map_image(metadata)
    if map_bytes:
        story.append(pdf_image_from_bytes(map_bytes, 155*mm, 90*mm))
        story.append(P("Map is a coordinate plot based on user-entered latitude/longitude. It is not a surveyed boundary or navigational basemap."))
        lat, lon = validate_coordinates(metadata.get("latitude"), metadata.get("longitude"))
        if lat is not None and lon is not None:
            google_url, _ = google_maps_urls(lat, lon)
            story.append(Paragraph(
                f'<link href="{google_url}" color="#0645AD"><u>Open this sampling location in Google Maps</u></link>',
                styles["BodyMP"],
            ))
    else:
        story.append(P("No valid latitude/longitude was supplied. Add sampling coordinates to include a location map."))

    # 6 Images
    story.append(P(f"6. {headings[7]}", "SectionMP"))
    for idx, item in enumerate(batch_results, start=1):
        story.append(P(f"Image {idx}: {item['filename']} | {len(item['detections'])} suspected object(s)", "SubMP"))
        cells = [[pdf_image_from_bytes(item.get("original_png"), 80*mm, 58*mm), pdf_image_from_bytes(item.get("annotated_png"), 80*mm, 58*mm)]]
        img_table = Table(cells, colWidths=[85*mm, 85*mm])
        img_table.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"MIDDLE"),("ALIGN",(0,0),(-1,-1),"CENTER"),("BOX",(0,0),(-1,-1),.4,colors.HexColor("#B2C4CE")),("LEFTPADDING",(0,0),(-1,-1),3),("RIGHTPADDING",(0,0),(-1,-1),3),("TOPPADDING",(0,0),(-1,-1),3),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
        story.append(img_table)
        story.append(P("Left: original microscope image. Right: OpenCV contours and bounding boxes. Boxes identify segmented objects, not chemically confirmed plastics.", "SmallMP"))

    # 7 Particle measurements
    story.append(P(f"7. {headings[8]}", "SectionMP"))
    particle_rows = [[P("Img", "CellMP"), P("No.", "CellMP"), P("Class", "CellMP"), P("Box (x,y,w,h)", "CellMP"), P("Area px²", "CellMP"), P("W µm", "CellMP"), P("H µm", "CellMP")]]
    for item in batch_results:
        for d in item["detections"]:
            particle_rows.append([
                P(item["filename"][:16], "CellMP"), P(str(d["particle_no"]), "CellMP"), P(d["morphology"], "CellMP"),
                P(f"{d['x_px']},{d['y_px']},{d['width_px']},{d['height_px']}", "CellMP"), P(str(d["area_px2"]), "CellMP"),
                P("—" if d.get("width_um") is None else str(d["width_um"]), "CellMP"),
                P("—" if d.get("height_um") is None else str(d["height_um"]), "CellMP")
            ])
    if len(particle_rows) == 1:
        particle_rows.append([P("—", "CellMP") for _ in range(7)])
    t = LongTable(particle_rows, colWidths=[22*mm, 11*mm, 29*mm, 45*mm, 23*mm, 22*mm, 22*mm], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#15344D")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.3,colors.HexColor("#B5C5CE")),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),3),("RIGHTPADDING",(0,0),(-1,-1),3),("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4)]))
    story.append(t)

    # 8 Parent source hypotheses
    story.append(P(f"8. {headings[9]}", "SectionMP"))
    for label, count in class_counts.items():
        guide = MORPHOLOGY_GUIDANCE[label]
        story.append(P(f"{label} ({count} objects)", "SubMP"))
        story.append(P(f"Observed properties: {guide['properties']}"))
        story.append(P(f"Tentative parent product/source hypothesis: {guide['parent']}"))
        story.append(P(f"Possible source pathways: {guide['sources']}"))
        story.append(P(f"Possible causes: {guide['causes']}"))
        story.append(P(f"Suggested solutions / prevention: {guide['solutions']}"))
        story.append(P("Polymer identity: Not determined from optical morphology. FTIR/Raman or another validated analytical technique is required."))

    # 9 Practical solution plans (category-specific, indicative and evidence-aware)
    story.append(P("9. Practical solution plans: methods, equipment and indicative costs", "SectionMP"))
    story.append(P("These are preliminary intervention options selected from the observed morphology category. They are not proof of the particle's source. Costs are broad India planning estimates in INR, not quotations; confirm current prices, site permissions, maintenance needs and local waste-treatment arrangements before implementation."))
    for label, count in class_counts.items():
        plan = SOLUTION_PLANS.get(label, SOLUTION_PLANS["Uncertain / other"])
        story.append(P(f"{label} — {count} suspected object(s)", "SubMP"))
        story.append(P(f"Objective: {plan['objective']}"))
        story.append(P("Suggested implementation sequence:", "MinorMP"))
        for idx, (heading, detail) in enumerate(plan["actions"], start=1):
            story.append(P(f"{idx}. {heading}: {detail}"))
        story.append(P(f"Equipment/materials: {plan['equipment']}"))
        story.append(P(f"Indicative cost: {plan['cost']}"))
        story.append(P(f"Monitoring and expected measurable outcome: {plan['measure']}"))
        story.append(P("Evidence note: select and validate the intervention using local source surveys and the cited literature; a visual morphology label alone is insufficient to assign the source."))

    # 10 Literature
    story.append(P(f"10. {headings[10]}", "SectionMP"))
    if literature:
        for c in literature[:20]:
            story.append(P(f"Source: {c['source']} | Page/section: {c['page']}", "SubMP"))
            story.append(P(c["text"][:1300]))
    else:
        story.append(P("No literature documents were attached to this analysis. Literature-based conclusions cannot be generated from absent sources."))

    # 10 Offline research interpretation
    story.append(P(f"11. {headings[11]}", "SectionMP"))
    story.append(P(research_text if research_text else "No offline research interpretation was generated. The report includes image screening and uploaded-source extraction only."))

    # 11 Discussion/recommendations
    story.append(P(f"12. {headings[12]}", "SectionMP"))
    story.append(P("Manually review detected objects against original microscope images. Maintain procedural blanks and contamination controls. Record sample volume, filtration method and microscope calibration. Interpret possible source pathways cautiously. Confirm polymer identity using validated chemical analysis before reporting polymer-specific conclusions."))
    for label in class_counts:
        g = MORPHOLOGY_GUIDANCE[label]
        plan = SOLUTION_PLANS.get(label, SOLUTION_PLANS["Uncertain / other"])
        story.append(P(f"{label} — prevention: {g['solutions']}"))
        story.append(P(f"Implementation focus: {plan['objective']} Equipment: {plan['equipment']} Indicative cost: {plan['cost']}"))

    # 12 limitations
    story.append(P(f"13. {headings[13]}", "SectionMP"))
    story.append(P("This prototype uses thresholding, contours and geometric features. Natural fibres, organic debris, mineral particles, air bubbles, dust and imaging artefacts can resemble plastic. A morphology label is not proof of plastic. The suggested parent product/source is a tentative hypothesis, not a proven origin. Polymer identity (PE, PP, PET, PS, PVC, nylon and others) cannot be established from shape or colour. FTIR, Raman or another validated method is required. Pixel dimensions are converted to micrometres only when the user supplies a valid microscope calibration."))

    # signoff
    story.append(Spacer(1, 10*mm))
    sign = [[P(headings[14], "CellMP"), P(headings[15], "CellMP")], [P("Name: __________________________", "CellMP"), P("Name: __________________________", "CellMP")], [P("Signature: ______________________", "CellMP"), P("Signature: ______________________", "CellMP")], [P("Date: ___________________________", "CellMP"), P("Date: ___________________________", "CellMP")]]
    t = Table(sign, colWidths=[85*mm, 85*mm], rowHeights=[10*mm, 14*mm, 14*mm, 14*mm])
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#15344D")),("TEXTCOLOR",(0,0),(-1,0),colors.white),("GRID",(0,0),(-1,-1),.45,colors.HexColor("#9DB3C1")),("VALIGN",(0,0),(-1,-1),"MIDDLE"),("LEFTPADDING",(0,0),(-1,-1),7)]))
    story.append(t)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue(), report_id

# -----------------------------
# History persistence: SQLite always; Supabase optional for cloud persistence
# -----------------------------
def save_record(record: dict[str, Any]) -> tuple[bool, str]:
    # Local history works on a laptop. On Streamlit Cloud use Supabase secrets for persistence.
    with sqlite3.connect(DB_PATH) as con:
        con.execute("""INSERT OR REPLACE INTO analyses
            (record_id, created_at, batch_id, study_title, sample_id, location, latitude, longitude,
             image_count, particle_count, metadata_json, results_json, literature_json, research_summary, report_pdf)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (record["record_id"], record["created_at"], record["batch_id"], record["study_title"], record["sample_id"],
             record["location"], record["latitude"], record["longitude"], record["image_count"], record["particle_count"],
             json.dumps(record["metadata"], ensure_ascii=False), json.dumps(record["results"], ensure_ascii=False),
             json.dumps(record["literature"], ensure_ascii=False), record["research_summary"], sqlite3.Binary(record["pdf"]))
        )
        con.commit()
    client = get_supabase_client()
    if client is not None:
        try:
            bucket = get_secret("SUPABASE_REPORTS_BUCKET", "microplastic-reports")
            report_path = f"{record['record_id']}.pdf"
            client.storage.from_(bucket).upload(report_path, record["pdf"], {"content-type": "application/pdf", "upsert": "true"})
            client.table("analyses").upsert({
                "record_id": record["record_id"], "created_at": record["created_at"], "batch_id": record["batch_id"],
                "study_title": record["study_title"], "sample_id": record["sample_id"], "location": record["location"],
                "latitude": record["latitude"], "longitude": record["longitude"], "image_count": record["image_count"],
                "particle_count": record["particle_count"], "metadata_json": record["metadata"], "results_json": record["results"],
                "literature_json": record["literature"], "research_summary": record["research_summary"], "report_path": report_path
            }).execute()
            return True, "Saved to local history and Supabase cloud history."
        except Exception as exc:
            return False, f"Saved locally, but Supabase upload failed: {exc}"
    return True, "Saved to this app's local SQLite history. Configure Supabase for persistent cloud history."


def read_local_history(limit: int = 100) -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as con:
        return pd.read_sql_query("SELECT record_id, created_at, study_title, sample_id, location, image_count, particle_count FROM analyses ORDER BY created_at DESC LIMIT ?", con, params=(limit,))


def load_local_record(record_id: str) -> dict[str, Any] | None:
    with sqlite3.connect(DB_PATH) as con:
        row = con.execute("SELECT * FROM analyses WHERE record_id=?", (record_id,)).fetchone()
        if not row:
            return None
        cols = [x[0] for x in con.execute("PRAGMA table_info(analyses)").fetchall()]
    # table_info returns cid,name,type...; use explicit mapping
    names = ["record_id", "created_at", "batch_id", "study_title", "sample_id", "location", "latitude", "longitude", "image_count", "particle_count", "metadata_json", "results_json", "literature_json", "research_summary", "report_pdf"]
    item = dict(zip(names, row))
    item["report_pdf"] = bytes(item["report_pdf"]) if item["report_pdf"] is not None else b""
    return item


def read_history(limit: int = 100) -> pd.DataFrame:
    """Read cloud history when configured; otherwise use the local SQLite history."""
    client = get_supabase_client()
    if client is not None:
        try:
            response = client.table("analyses").select(
                "record_id,created_at,study_title,sample_id,location,image_count,particle_count,latitude,longitude"
            ).order("created_at", desc=True).limit(limit).execute()
            data = response.data or []
            return pd.DataFrame(data)
        except Exception as exc:
            st.warning(f"Cloud history could not be read; showing local records instead. Details: {exc}")
    return read_local_history(limit)


def load_history_record(record_id: str) -> dict[str, Any] | None:
    """Load a selected record and download its private PDF from Supabase when available."""
    client = get_supabase_client()
    if client is not None:
        try:
            response = client.table("analyses").select("*").eq("record_id", record_id).limit(1).execute()
            if response.data:
                item = response.data[0]
                item["report_pdf"] = b""
                report_path = item.get("report_path")
                if report_path:
                    bucket = get_secret("SUPABASE_REPORTS_BUCKET", "microplastic-reports")
                    item["report_pdf"] = client.storage.from_(bucket).download(report_path)
                item["results_json"] = json.dumps(item.get("results_json", []), ensure_ascii=False)
                return item
        except Exception as exc:
            st.warning(f"Could not load this cloud history record: {exc}")
    return load_local_record(record_id)

# -----------------------------
# Begin app
# -----------------------------
init_db()
if "literature_chunks" not in st.session_state:
    st.session_state["literature_chunks"] = load_bundled_literature()
with st.sidebar:
    language_name = st.selectbox(tr("language", "en"), list(LANGUAGES.keys()), index=0)
    lang = LANGUAGES[language_name]
    st.markdown("---")
    st.subheader("🔬 Lab controls")
    threshold_label = st.selectbox(tr("contrast", lang), [tr("dark_light", lang), tr("light_dark", lang)], index=0)
    threshold_mode = "Dark particles on light background" if threshold_label == tr("dark_light", lang) else "Light particles on dark background"
    min_area = int(st.number_input(tr("min_area", lang), min_value=1, max_value=1000000, value=20, step=5))
    max_area = int(st.number_input(tr("max_area", lang), min_value=10, max_value=10000000, value=50000, step=100))
    blur_size = int(st.slider(tr("blur", lang), 1, 15, 5, step=2))
    st.caption(f"Maximum {MAX_IMAGES} images per batch. Each image: {MAX_IMAGE_MB} MB maximum; total batch: {MAX_BATCH_MB} MB maximum.")
    st.caption(f"Bundled literature loaded: {len(st.session_state.get('literature_chunks', []))} text section(s) from the literature/ folder.")
    st.markdown("---")
    report_font = st.file_uploader("Optional Unicode TTF font for regional-language PDF", type=["ttf"], help="Upload a licensed font that supports your selected script. On Windows, Times New Roman is detected automatically when installed.")

st.markdown(f"""
<div class="lab-hero">
  <h1>🔬 {tr('title', lang)}</h1>
  <p>{tr('subtitle', lang)}</p>
</div>
""", unsafe_allow_html=True)

st.info("Scientific screening notice: this tool identifies suspected particle shapes. It cannot prove plastic composition or identify PE/PP/PET/PVC/PS/nylon from an optical image. FTIR/Raman or another validated chemical method is needed.")

tab_img, tab_lit, tab_hist = st.tabs([tr("tab_analyse", lang), tr("tab_literature", lang), tr("tab_history", lang)])

# -----------------------------
# Image analysis tab
# -----------------------------
with tab_img:
    st.subheader(tr("project", lang))
    with st.form("project_metadata_form"):
        c1, c2 = st.columns(2)
        with c1:
            study_title = st.text_input(tr("project_title", lang), value="Microplastic Contamination in River Water of Dakshina Kannada")
            researcher = st.text_input(tr("researcher", lang))
            institution = st.text_input(tr("institution", lang), value="Vivekananda College of Engineering and Technology, Puttur")
            department = st.text_input(tr("department", lang), value="Civil Engineering")
            guide = st.text_input(tr("guide", lang))
            sample_id = st.text_input(tr("sample_id", lang), value=f"DK-{datetime.now().strftime('%Y%m%d')}-01")
            river = st.text_input(tr("river", lang))
            location = st.text_input(tr("location", lang))
            district = st.text_input(tr("district", lang), value="Dakshina Kannada")
            state = st.text_input(tr("state", lang), value="Karnataka")
        with c2:
            collection_date = st.date_input(tr("collection_date", lang), value=date.today())
            collection_time = st.time_input(tr("collection_time", lang), value=time(9, 0))
            sample_volume = st.text_input(tr("volume", lang), placeholder="e.g. 500 mL")
            filter_size = st.text_input(tr("filter", lang), placeholder="e.g. 0.45 µm; enter actual value")
            magnification = st.text_input(tr("magnification", lang), placeholder="e.g. 40x")
            calibration = st.number_input(tr("calibration", lang), min_value=0.0, value=0.0, step=0.01, help="Enter micrometres per pixel only if calibrated with a stage micrometer. Leave 0 if unknown.")
            latitude_text = st.text_input(tr("latitude", lang), placeholder="e.g. 12.87")
            longitude_text = st.text_input(tr("longitude", lang), placeholder="e.g. 74.88")
            method = st.text_area(tr("method", lang), placeholder="Describe filtration, sample preparation, microscope and imaging conditions.", height=100)
            confirmation = st.selectbox(tr("confirmation", lang), ["Not tested – visual screening only", "FTIR tested – details in notes", "Raman tested – details in notes", "Other validated method – details in notes"])
        notes = st.text_area(tr("notes", lang), height=70)
        metadata_saved = st.form_submit_button("Save project/sample details")
    if metadata_saved:
        lat, lon = validate_coordinates(latitude_text, longitude_text)
        st.session_state["metadata"] = {
            "study_title": study_title, "researcher": researcher, "institution": institution, "department": department,
            "guide": guide, "sample_id": sample_id, "river": river, "location": location, "district": district, "state": state,
            "collection_date": collection_date.isoformat(), "collection_time": collection_time.strftime("%H:%M"),
            "sample_volume": sample_volume, "filter_size": filter_size, "magnification": magnification,
            "calibration": calibration if calibration > 0 else None, "latitude": lat, "longitude": lon,
            "method": method, "confirmation": confirmation, "notes": notes,
            "threshold_mode": threshold_mode, "min_area": min_area, "max_area": max_area, "blur_size": blur_size,
            "language": language_name,
        }
        if (latitude_text or longitude_text) and lat is None:
            st.warning("Coordinates are invalid or incomplete. Enter valid decimal latitude and longitude to add the map.")
        else:
            st.success("Project and sample details saved for this batch.")

    uploaded_images = st.file_uploader(tr("upload_images", lang), type=["jpg", "jpeg", "png", "tif", "tiff"], accept_multiple_files=True, key="multi_microscope_images")
    if uploaded_images:
        if len(uploaded_images) > MAX_IMAGES:
            st.error(f"You uploaded {len(uploaded_images)} images. The current batch limit is {MAX_IMAGES}. Please split them into smaller batches.")
        else:
            total_mb = sum(len(f.getvalue()) for f in uploaded_images) / (1024 * 1024)
            st.caption(f"{len(uploaded_images)} image(s) selected | total {total_mb:.1f} MB")
            if any(len(f.getvalue()) > MAX_IMAGE_MB * 1024 * 1024 for f in uploaded_images):
                st.error(f"Each image must be {MAX_IMAGE_MB} MB or smaller.")
            elif total_mb > MAX_BATCH_MB:
                st.error(f"The total image batch is {total_mb:.1f} MB. Limit is {MAX_BATCH_MB} MB; split into smaller batches.")
            else:
                preview_cols = st.columns(min(4, len(uploaded_images)))
                for i, f in enumerate(uploaded_images[:8]):
                    try:
                        im = Image.open(io.BytesIO(f.getvalue())).convert("RGB")
                        with preview_cols[i % len(preview_cols)]:
                            st.image(im, caption=f.name, width="stretch")
                    except Exception:
                        st.warning(f"Could not preview {f.name}.")
    if st.button(tr("analyze", lang), type="primary", disabled=not uploaded_images or len(uploaded_images) > MAX_IMAGES or sum(len(f.getvalue()) for f in uploaded_images) > MAX_BATCH_MB * 1024 * 1024 or any(len(f.getvalue()) > MAX_IMAGE_MB * 1024 * 1024 for f in uploaded_images)):
        metadata = st.session_state.get("metadata")
        if not metadata:
            st.error("First complete and save the project/sample details form.")
        else:
            results_batch = []
            progress = st.progress(0, text="Preparing image analysis...")
            for i, file in enumerate(uploaded_images):
                try:
                    raw = file.getvalue()
                    pil = Image.open(io.BytesIO(raw))
                    pil = ImageOps.exif_transpose(pil).convert("RGB")
                    rgb = np.array(pil)
                    mask, annotated, detections = analyze_image(rgb, threshold_mode, min_area, max_area, blur_size, metadata.get("calibration"))
                    for d in detections:
                        d["filename"] = file.name
                    original_buffer = io.BytesIO()
                    pil.save(original_buffer, format="PNG", optimize=True)
                    annotated_buffer = io.BytesIO()
                    Image.fromarray(annotated).save(annotated_buffer, format="PNG", optimize=True)
                    results_batch.append({
                        "filename": file.name, "rgb": rgb, "mask": mask, "annotated": annotated,
                        "original_png": original_buffer.getvalue(), "annotated_png": annotated_buffer.getvalue(),
                        "detections": detections,
                    })
                except Exception as exc:
                    st.warning(f"Could not analyse {file.name}: {exc}")
                progress.progress((i + 1) / len(uploaded_images), text=f"Analysed {i + 1} of {len(uploaded_images)} images")
            progress.empty()
            st.session_state["batch_results"] = results_batch
            st.session_state["batch_id"] = str(uuid.uuid4())
            st.session_state.pop("research_summary", None)
            st.success(f"Completed screening of {len(results_batch)} image(s).")

    batch_results = st.session_state.get("batch_results", [])
    if batch_results:
        all_dets = [d for r in batch_results for d in r["detections"]]
        st.divider()
        st.subheader(tr("summary", lang))
        m1, m2, m3 = st.columns(3)
        m1.metric("Images analysed", len(batch_results))
        m2.metric(tr("count", lang), len(all_dets))
        m3.metric("Morphology groups", len(set(d["morphology"] for d in all_dets)))
        class_counts = Counter(d["morphology"] for d in all_dets)
        chart_col, map_col = st.columns(2)
        with chart_col:
            st.markdown(f"#### {tr('class_chart', lang)}")
            chart_df = pd.DataFrame([{"Morphology": k, "Count": v} for k, v in class_counts.items()])
            if not chart_df.empty:
                st.bar_chart(chart_df.set_index("Morphology"))
        with map_col:
            st.markdown(f"#### {tr('map', lang)}")
            meta = st.session_state.get("metadata", {})
            lat, lon = validate_coordinates(meta.get("latitude"), meta.get("longitude"))
            if lat is not None:
                google_url, embed_url = google_maps_urls(lat, lon)
                st.iframe(
                    embed_url,
                    height=400,
                    alt=f"Google map showing the sampling location at latitude {lat:.6f}, longitude {lon:.6f}",
                )
                st.link_button(
                    "Open in Google Maps",
                    google_url,
                    width="stretch",
                )
                st.caption(f"{meta.get('location') or meta.get('river') or 'Sampling location'} — coordinate marker supplied by user")
            else:
                st.info("Enter valid latitude and longitude in sample details to display a sampling-site map.")
        st.markdown("### Image-by-image review")
        for idx, item in enumerate(batch_results, start=1):
            with st.expander(f"{idx}. {item['filename']} — {len(item['detections'])} suspected object(s)", expanded=(idx == 1)):
                a, b = st.columns(2)
                with a:
                    st.image(item["rgb"], caption="Original microscope image", width="stretch")
                with b:
                    st.image(item["annotated"], caption="OpenCV screening boxes", width="stretch")
                if item["detections"]:
                    st.dataframe(pd.DataFrame(item["detections"]), width="stretch")
                else:
                    st.info("No objects passed the current area/threshold filters.")
        st.markdown("### Category properties and tentative parent-product hypotheses")
        for label in class_counts:
            guide = MORPHOLOGY_GUIDANCE[label]
            with st.expander(f"{label} — {class_counts[label]} object(s)"):
                st.write("**Observed properties:**", guide["properties"])
                st.write("**Possible parent product/source (hypothesis):**", guide["parent"])
                st.write("**Possible source pathway:**", guide["sources"])
                st.write("**Possible causes:**", guide["causes"])
                st.write("**Prevention / solutions:**", guide["solutions"])
                plan = SOLUTION_PLANS.get(label, SOLUTION_PLANS["Uncertain / other"])
                st.write("**Practical objective:**", plan["objective"])
                st.write("**Suggested steps:**")
                for step_no, (step_title, step_detail) in enumerate(plan["actions"], start=1):
                    st.write(f"{step_no}. **{step_title}:** {step_detail}")
                st.write("**Equipment required:**", plan["equipment"])
                st.write("**Indicative cost (INR):**", plan["cost"])
                st.write("**Monitoring / measurable outcome:**", plan["measure"])
                st.warning("This is a tentative morphology-based hypothesis, not confirmed origin or polymer identification. Cost ranges are planning estimates, not quotations.")
        st.warning(tr("polymer_warning", lang))
        st.info(tr("parent_warning", lang))

        meta = st.session_state.get("metadata", {})
        lit_chunks = st.session_state.get("literature_chunks", [])
        if lit_chunks:
            matched = retrieve_relevant_chunks(lit_chunks, "microplastic fibres fragments films pellets beads foam source weathering textile packaging wastewater river", 8)
            st.markdown("### Related uploaded literature")
            for c in matched:
                with st.expander(f"{c['source']} — {c['page']}"):
                    st.write(c["text"][:1800])

        # Generate and save full PDF
        if st.button(tr("pdf", lang), type="primary"):
            with st.spinner("Creating charts, map, image plates and the PDF report..."):
                try:
                    font_bytes = report_font.getvalue() if report_font else None
                    research_text = st.session_state.get("research_summary", "")
                    last_q = st.session_state.get("last_research_question", "")
                    last_a = st.session_state.get("last_research_answer", "")
                    if last_q and last_a:
                        research_text = (research_text + "\n\nResearch question: " + last_q + "\nLiterature assistant answer: " + last_a).strip()
                    pdf_bytes, report_id = create_pdf_report(meta, batch_results, lit_chunks, research_text, lang, font_bytes)
                    filename = f"{safe_filename(meta.get('sample_id') or 'microplastic')}_{report_id}.pdf"
                    (REPORT_DIR / filename).write_bytes(pdf_bytes)
                    result_json = [{"filename": r["filename"], "detections": r["detections"]} for r in batch_results]
                    lat, lon = validate_coordinates(meta.get("latitude"), meta.get("longitude"))
                    record = {
                        "record_id": report_id, "created_at": datetime.now().isoformat(timespec="seconds"),
                        "batch_id": st.session_state.get("batch_id", ""), "study_title": meta.get("study_title", ""),
                        "sample_id": meta.get("sample_id", ""), "location": meta.get("location", ""),
                        "latitude": lat, "longitude": lon, "image_count": len(batch_results), "particle_count": len(all_dets),
                        "metadata": meta, "results": result_json, "literature": [{"source": c["source"], "page": c["page"], "text": c["text"][:3500]} for c in lit_chunks[:30]],
                        "research_summary": research_text, "pdf": pdf_bytes,
                    }
                    saved, message = save_record(record)
                    st.session_state["generated_pdf"] = pdf_bytes
                    st.session_state["generated_pdf_name"] = filename
                    st.session_state["generated_report_id"] = report_id
                    st.success(f"Report {report_id} generated. {message}")
                    if not saved:
                        st.warning(message)
                except Exception as exc:
                    st.error(f"PDF generation failed: {exc}")
        if st.session_state.get("generated_pdf"):
            st.download_button(tr("download", lang), data=st.session_state["generated_pdf"], file_name=st.session_state.get("generated_pdf_name", "microplastic_report.pdf"), mime="application/pdf", type="primary")

# -----------------------------
# Literature and offline research tab
# -----------------------------
with tab_lit:
    st.subheader(tr("docs", lang))
    st.caption(tr("docs_help", lang) + " For automatic startup reading, put reference files inside the project's literature/ folder; PDFs are extracted locally when the app starts.")
    literature_uploads = st.file_uploader(
        "Attach literature / previous project reports",
        type=["pdf", "docx", "txt", "md"],
        accept_multiple_files=True,
        key="literature_files",
    )

    if st.button(tr("extract", lang), disabled=not literature_uploads):
        extracted: list[dict[str, str]] = load_bundled_literature()
        for file in literature_uploads:
            try:
                extracted.extend(extract_document(file))
            except Exception as exc:
                st.error(f"Could not read {file.name}: {exc}")
        original_chars = sum(len(x["text"]) for x in extracted)
        extracted = trim_literature_chunks(extracted, MAX_REFERENCE_CHARS)
        if sum(len(x["text"]) for x in extracted) < original_chars:
            st.warning(f"Reference text was limited to {MAX_REFERENCE_CHARS:,} characters for this analysis session.")
        st.session_state["literature_chunks"] = extracted
        st.success(f"Loaded {len(extracted)} text section(s), including bundled references and {len(literature_uploads)} uploaded document(s).")

    chunks = st.session_state.get("literature_chunks", [])
    if chunks:
        st.write(f"Loaded {len(chunks)} document section(s). Sources are referenced by filename and page/section.")
        source_names = sorted(set(c["source"] for c in chunks))
        st.write("**Uploaded source files:** " + ", ".join(source_names))
        with st.expander("Preview extracted literature text"):
            for c in chunks[:12]:
                st.markdown(f"**{c['source']} — {c['page']}**")
                st.write(c["text"][:1200])
    else:
        st.info("No readable literature is loaded. Place PDF/DOCX/TXT/MD files in the app's literature/ folder and restart, or upload documents here.")

    st.divider()
    st.subheader("Offline Research Recommendation Engine")
    st.success("Available without an API key, downloaded AI model, external AI service or internet connection after installation.")
    st.caption("This is a transparent rule-based research assistant. It combines OpenCV morphology observations, a fixed scientific guidance table and keyword-based retrieval from the documents you upload. It is not a trained or generative AI model.")

    batch_results = st.session_state.get("batch_results", [])
    metadata = st.session_state.get("metadata", {})

    if st.button("Generate offline research recommendations", type="primary", disabled=not batch_results):
        with st.spinner("Preparing morphology summary and matching uploaded literature..."):
            offline_text = create_offline_interpretation(batch_results, metadata, chunks, language_name)
        st.session_state["offline_summary"] = offline_text
        st.session_state["research_summary"] = offline_text
        st.success("Offline research interpretation generated. You can include it in the PDF report.")

    if st.session_state.get("offline_summary"):
        st.markdown(st.session_state["offline_summary"])

    st.divider()
    st.subheader("Ask a research question")
    question = st.text_area(
        tr("question", lang),
        placeholder="Example: What possible sources of fibres are described in my uploaded papers, and what prevention measures are suggested?",
        key="research_question_input",
    )
    if st.button(tr("ask", lang), disabled=not question.strip()):
        answer = answer_offline_question(
            question.strip(),
            batch_results,
            chunks,
            language_name,
        )
        st.session_state["last_research_answer"] = answer
        st.session_state["last_research_question"] = question.strip()
        previous = st.session_state.get("research_summary", "")
        addition = "\n\n## Research question and answer\n\n" + answer
        st.session_state["research_summary"] = (previous + addition).strip()
        st.success("The offline answer is ready. It uses available image observations and matching uploaded text.")

    if st.session_state.get("last_research_answer"):
        st.markdown("### Research assistant answer")
        st.markdown(st.session_state["last_research_answer"])

    st.info("Scientific safeguard: this engine suggests broad parent-product categories only as hypotheses. Optical appearance cannot prove plastic composition or identify PE, PP, PET, PS, PVC or nylon. Check cited passages in the original documents and use FTIR, Raman or another validated method for polymer confirmation.")

# -----------------------------
# History tab
# -----------------------------
with tab_hist:
    st.subheader(tr("history", lang))
    hist = read_history(100)
    if hist.empty:
        st.info("No saved reports yet. Analyse images and generate a PDF report to create a history record.")
    else:
        st.dataframe(hist, width="stretch", hide_index=True)
        ids = hist["record_id"].astype(str).tolist()
        chosen = st.selectbox("Select a saved report", ids)
        record = load_history_record(chosen)
        if record:
            st.markdown(f"**Study:** {record['study_title']}  \n**Sample:** {record['sample_id']}  \n**Location:** {record['location']}  \n**Images:** {record['image_count']}  \n**Suspected objects:** {record['particle_count']}")
            if record["report_pdf"]:
                st.download_button("Download saved PDF", data=record["report_pdf"], file_name=f"{chosen}.pdf", mime="application/pdf")
            saved_results_json = record.get("results_json", "[]")
            if not isinstance(saved_results_json, str):
                saved_results_json = json.dumps(saved_results_json, ensure_ascii=False, indent=2)
            st.download_button("Download saved analysis JSON", data=saved_results_json, file_name=f"{chosen}_results.json", mime="application/json")
            try:
                parsed = json.loads(saved_results_json)
                rows = [d for image_item in parsed for d in image_item.get("detections", [])]
                if rows:
                    st.dataframe(pd.DataFrame(rows), width="stretch")
            except Exception:
                pass
    st.divider()
    st.markdown("### History map")
    if not hist.empty:
        geo = hist.copy()
        if {"latitude", "longitude"}.issubset(geo.columns):
            geo = geo.dropna(subset=["latitude", "longitude"])
        else:
            with sqlite3.connect(DB_PATH) as con:
                geo = pd.read_sql_query("SELECT sample_id, location, latitude, longitude FROM analyses WHERE latitude IS NOT NULL AND longitude IS NOT NULL", con)
        if not geo.empty:
            map_data = geo[["latitude", "longitude"]].astype(float)
            st.map(map_data, zoom=6, alt=f"Saved sampling locations; {len(map_data)} coordinate marker(s)")
            for _, row in geo.drop_duplicates(subset=["latitude", "longitude"]).head(10).iterrows():
                lat = float(row["latitude"])
                lon = float(row["longitude"])
                google_url, _ = google_maps_urls(lat, lon)
                label = str(row.get("location") or row.get("sample_id") or "Sampling location")
                st.link_button(f"Google Maps — {label}", google_url, width="stretch")
            st.caption("Map markers use the latitude and longitude entered during sample registration.")
        else:
            st.caption("No saved sample coordinates are available yet.")

st.divider()
st.caption("Microplastic Research & Image Analysis Lab | OpenCV morphology screening | Offline research recommendations | Chemical identification must be validated independently.")
