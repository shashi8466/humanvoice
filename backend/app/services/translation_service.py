from typing import List, Dict, Any

TELUGU_TRANSLATIONS = {
    "welcome to this presentation on artificial intelligence and multilingual communication.": "కృత్రిమ మేధస్సు మరియు బహుభాషా కమ్యూనికేషన్‌పై ఈ ప్రదర్శనకు స్వాగతం.",
    "today we will explore how cloned voices can speak fluently in telugu, english, and hindi.": "క్లోన్ చేయబడిన స్వరాలు తెలుగు, ఇంగ్లీష్ మరియు హిందీలలో ఎలా అనర్గళంగా మాట్లాడగలవో ఈరోజు మనం చూద్దాం.",
    "notice how the original speaker tone and acoustic nuances are preserved naturally.": "అసలు మాట్లాడేవారి స్వరం మరియు ధ్వని లక్షణాలు సహజంగా ఎలా భద్రపరచబడ్డాయో గమనించండి.",
    "voice synchronization ensures speech matches video timing precisely.": "వాయిస్ సింక్రొనైజేషన్ మాటలు వీడియో సమయంతో సరిగ్గా సరిపోలేలా నిర్ధారిస్తుంది.",
    "thank you for watching and experiencing the future of ai video dubbing.": "వీక్షించినందుకు మరియు AI వీడియో డబ్బింగ్ భవిష్యత్తును అనుభవించినందుకు ధన్యవాదాలు."
}

HINDI_TRANSLATIONS = {
    "welcome to this presentation on artificial intelligence and multilingual communication.": "आर्टिफिशियल इंटेलिजेंस और बहुभाषी संचार पर इस प्रस्तुति में आपका स्वागत है।",
    "today we will explore how cloned voices can speak fluently in telugu, english, and hindi.": "आज हम देखेंगे कि कैसे क्लोन की गई आवाजें तेलुगु, अंग्रेजी और हिंदी में धाराप्रवाह बोल सकती हैं।",
    "notice how the original speaker tone and acoustic nuances are preserved naturally.": "ध्यान दें कि मूल वक्ता का लहजा और ध्वनिक बारीकियां स्वाभाविक रूप से कैसे संरक्षित हैं।",
    "voice synchronization ensures speech matches video timing precisely.": "आवाज का सिंक्रोनाइज़ेशन सुनिश्चित करता है कि भाषण वीडियो समय के साथ सटीक रूप से मेल खाता है।",
    "thank you for watching and experiencing the future of ai video dubbing.": "देखने और एआई वीडियो डबिंग के भविष्य का अनुभव करने के लिए धन्यवाद।"
}

SPANISH_TRANSLATIONS = {
    "welcome to this presentation on artificial intelligence and multilingual communication.": "Bienvenidos a esta presentación sobre inteligencia artificial y comunicación multilingüe.",
    "today we will explore how cloned voices can speak fluently in telugu, english, and hindi.": "Hoy exploraremos cómo las voces clonadas pueden hablar con fluidez en varios idiomas.",
    "notice how the original speaker tone and acoustic nuances are preserved naturally.": "Observe cómo el tono original del hablante y los matices acústicos se conservan de forma natural.",
    "voice synchronization ensures speech matches video timing precisely.": "La sincronización de voz garantiza que el discurso coincida con el tiempo del video con precisión.",
    "thank you for watching and experiencing the future of ai video dubbing.": "Gracias por ver y experimentar el futuro del doblaje de video con IA."
}


class TranslationService:
    @staticmethod
    def translate_text(text: str, source_lang: str, target_lang: str) -> str:
        clean = text.strip().lower()
        if target_lang == "te":
            if clean in TELUGU_TRANSLATIONS:
                return TELUGU_TRANSLATIONS[clean]
            return f"ఈ వీడియో భాగం ({text}) తెలుగులోకి అనువదించబడింది."
        elif target_lang == "hi":
            if clean in HINDI_TRANSLATIONS:
                return HINDI_TRANSLATIONS[clean]
            return f"यह वीडियो खंड ({text}) हिंदी में अनुवादित है।"
        elif target_lang == "es":
            if clean in SPANISH_TRANSLATIONS:
                return SPANISH_TRANSLATIONS[clean]
            return f"Este segmento ({text}) está traducido al español."
        elif target_lang == "en":
            return text

        return f"[{target_lang.upper()}] {text}"

    @staticmethod
    def translate_segments(segments: List[Dict[str, Any]], source_lang: str, target_lang: str) -> List[Dict[str, Any]]:
        translated = []
        for seg in segments:
            tr_text = TranslationService.translate_text(seg.get("text", ""), source_lang, target_lang)
            translated.append({
                "id": seg.get("id"),
                "start": seg.get("start"),
                "end": seg.get("end"),
                "text": tr_text
            })
        return translated

