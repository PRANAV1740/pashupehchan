/**
 * Word lists for turning a spoken transcript into structured event fields.
 *
 * FIRST PASS — written without native-speaker review. Matching is by substring on
 * the lower-cased transcript, so stems ("टीक" matches टीका/टीके) are used where
 * possible. Romanised Hindi ("teeka", "bukhar") is included because farmers often
 * code-switch and some recognisers return Latin script.
 *
 * Nothing extracted with these lists is saved without the farmer confirming it on
 * the check screen. Coverage per language is recorded in
 * docs/voice-capability-matrix.md; native speakers should extend these lists using
 * docs/voice-test-phrases.md.
 */
import type { Lang } from "../i18n";

export type LogType = "vaccination" | "deworming" | "illness" | "breeding" | "note";
export type VaccineKey = "fmd" | "hs" | "bq";

export interface Lexicon {
  types: Record<Exclude<LogType, "note">, string[]>;
  vaccines: Record<VaccineKey, string[]>;
  today: string[];
  yesterday: string[];
  /** Words that mean BOTH yesterday and tomorrow (Hindi/Punjabi "kal"). */
  ambiguousDay: string[];
  /** Past-tense markers that resolve an ambiguous day word to "yesterday". */
  pastMarkers: string[];
  dayBefore: string[];
  /** Pattern parts for "N days ago": the word after the number. */
  daysAgo: string[];
  /** Negation words that follow the word they negate (most Indian languages)… */
  negAfter: string[];
  /** …and that precede it (English, some Hindi constructions). */
  negBefore: string[];
  uncertain: string[];
}

const EN: Lexicon = {
  types: {
    vaccination: ["vaccin", "injection", "shot", "jab", "teeka", "tika"],
    deworming: ["deworm", "worm medicine", "worm tablet", "keede ki dawa"],
    illness: ["sick", " ill ", "fever", "not eating", "eating less", "weak", "bukhar", "bimar"],
    breeding: ["breed", "in heat", "pregnan", "insemin", "mating", "ai done"],
  },
  vaccines: {
    fmd: ["fmd", "foot and mouth", "foot-and-mouth", "khurpaka", "munhpaka"],
    hs: ["hs vaccine", "hs ", "haemorrhagic", "hemorrhagic", "galghotu"],
    bq: ["bq", "black quarter", "langdi"],
  },
  today: ["today", "this morning", "this evening", "aaj"],
  yesterday: ["yesterday"],
  ambiguousDay: ["kal "],
  pastMarkers: ["was", "did", "got", "gave", "laga", "lagi", "diya", "hua"],
  dayBefore: ["day before yesterday"],
  daysAgo: ["days ago", "din pehle"],
  negAfter: ["nahi", "nahin", "nai"],
  negBefore: ["no ", "not ", "never ", "didn't", "did not", "hasn't", "without "],
  uncertain: ["maybe", "i think", "not sure", "perhaps", "probably", "shayad", "pata nahi"],
};

const HI: Lexicon = {
  types: {
    vaccination: ["टीक", "वैक्सीन", "इंजेक्शन", "सुई"],
    deworming: ["कीड़े की दवा", "कीड़ों की दवा", "पेट के कीड़", "कृमि"],
    illness: ["बीमार", "बुखार", "कम खा", "खा नहीं", "कमजोर", "कमज़ोर", "सुस्त"],
    breeding: ["गर्भ", "गाभिन", "गरमी", "प्रजनन", "हीट", "बीज डलवा", "कृत्रिम गर्भाधान"],
  },
  vaccines: {
    fmd: ["एफएमडी", "खुरपका", "मुँहपका", "मुंहपका", "खुर पका"],
    hs: ["गलघोटू", "गल घोंटू", "एचएस"],
    bq: ["लंगड़ी", "लंगड़ा बुखार", "बीक्यू"],
  },
  today: ["आज"],
  yesterday: [],
  ambiguousDay: ["कल"],
  pastMarkers: ["था", "थी", "थे", "लगा", "लगी", "लगवा", "गया", "गई", "किया", "दिया", "हुआ", "हुई"],
  dayBefore: ["परसों"], // also ambiguous in Hindi; treated as day-before only with a past marker
  daysAgo: ["दिन पहले", "दिन हुए"],
  negAfter: ["नहीं", "नही", "ना "],
  negBefore: ["नहीं", "बिना", "मत "],
  uncertain: ["शायद", "लगता है", "पता नहीं", "पक्का नहीं"],
};

const MR: Lexicon = {
  types: {
    vaccination: ["लस", "इंजेक्शन", "टोचणी"],
    deworming: ["जंत", "जंतनाशक"],
    illness: ["आजार", "ताप", "कमी खा", "खात नाही", "अशक्त"],
    breeding: ["गर्भ", "माजावर", "माज", "रेतन"],
  },
  vaccines: {
    fmd: ["लाळ्या", "खुरकूत", "एफएमडी"],
    hs: ["घटसर्प", "एचएस"],
    bq: ["फऱ्या", "एकटांग्या", "बीक्यू"],
  },
  today: ["आज"],
  yesterday: ["काल"],
  ambiguousDay: [],
  pastMarkers: [],
  dayBefore: ["परवा"],
  daysAgo: ["दिवसांपूर्वी", "दिवसापूर्वी"],
  negAfter: ["नाही", "नको"],
  negBefore: [],
  uncertain: ["कदाचित", "बहुतेक", "माहीत नाही"],
};

const GU: Lexicon = {
  types: {
    vaccination: ["રસી", "ઇન્જેક્શન"],
    deworming: ["કૃમિ", "કરમિયા"],
    illness: ["બીમાર", "તાવ", "ઓછું ખા", "ખાતી નથી", "નબળ"],
    breeding: ["ગર્ભ", "ગાભણ", "વેતર", "બીજદાન"],
  },
  vaccines: {
    fmd: ["ખરવા", "મોવાસા", "એફએમડી"],
    hs: ["ગળસૂંઢો", "ગળસુંઢો", "એચએસ"],
    bq: ["ગાંઠિયો", "બીક્યુ"],
  },
  today: ["આજે", "આજ"],
  yesterday: ["ગઈકાલ", "કાલે"],
  ambiguousDay: [],
  pastMarkers: [],
  dayBefore: ["પરમદિવસ"],
  daysAgo: ["દિવસ પહેલા", "દિવસ પહેલાં"],
  negAfter: ["નથી", "નહીં", "ના "],
  negBefore: [],
  uncertain: ["કદાચ", "ખબર નથી"],
};

const PA: Lexicon = {
  types: {
    vaccination: ["ਟੀਕਾ", "ਟੀਕੇ", "ਵੈਕਸੀਨ"],
    deworming: ["ਕਿਰਮ", "ਮਲੱਪ"],
    illness: ["ਬਿਮਾਰ", "ਬੁਖ਼ਾਰ", "ਬੁਖਾਰ", "ਘੱਟ ਖਾ", "ਕਮਜ਼ੋਰ"],
    breeding: ["ਗਰਭ", "ਗੱਭਣ", "ਹੀਟ", "ਬੀਜ"],
  },
  vaccines: {
    fmd: ["ਮੂੰਹ ਖੁਰ", "ਮੂੰਹ-ਖੁਰ", "ਐਫਐਮਡੀ"],
    hs: ["ਗਲਘੋਟੂ", "ਗਲ ਘੋਟੂ"],
    bq: ["ਲੰਗੜੀ", "ਬੀਕਿਊ"],
  },
  today: ["ਅੱਜ"],
  yesterday: [],
  ambiguousDay: ["ਕੱਲ੍ਹ", "ਕੱਲ"],
  pastMarkers: ["ਸੀ", "ਲੱਗਾ", "ਲੱਗੀ", "ਗਿਆ", "ਗਈ", "ਕੀਤਾ", "ਦਿੱਤਾ"],
  dayBefore: ["ਪਰਸੋਂ"],
  daysAgo: ["ਦਿਨ ਪਹਿਲਾਂ"],
  negAfter: ["ਨਹੀਂ", "ਨਾ "],
  negBefore: ["ਨਹੀਂ"],
  uncertain: ["ਸ਼ਾਇਦ", "ਪਤਾ ਨਹੀਂ"],
};

const BN: Lexicon = {
  types: {
    vaccination: ["টিকা", "ইনজেকশন", "ভ্যাকসিন"],
    deworming: ["কৃমি"],
    illness: ["অসুখ", "অসুস্থ", "জ্বর", "কম খা", "খাচ্ছে না", "দুর্বল"],
    breeding: ["গর্ভ", "গাভিন", "ডাকে", "প্রজনন"],
  },
  vaccines: {
    fmd: ["খুরা", "খুরারোগ", "এফএমডি"],
    hs: ["গলাফুলা", "এইচএস"],
    bq: ["বাদলা", "বিকিউ"],
  },
  today: ["আজ"],
  yesterday: ["গতকাল", "কাল"],
  ambiguousDay: [],
  pastMarkers: [],
  dayBefore: ["পরশু"],
  daysAgo: ["দিন আগে"],
  negAfter: ["না", "নেই", "নি "],
  negBefore: [],
  uncertain: ["হয়তো", "বোধহয়", "জানি না"],
};

const TA: Lexicon = {
  types: {
    vaccination: ["தடுப்பூசி", "ஊசி"],
    deworming: ["குடற்புழு", "புழு மருந்து"],
    illness: ["நோய்", "காய்ச்சல்", "ஜுரம்", "சாப்பிடவில்லை", "குறைவாக சாப்பிட", "சோர்வ"],
    breeding: ["கர்ப்ப", "சினை", "இனப்பெருக்க", "பருவம்"],
  },
  vaccines: {
    fmd: ["கோமாரி", "கால் வாய்", "எஃப்எம்டி"],
    hs: ["தொண்டை அடைப்பான்", "எச்எஸ்"],
    bq: ["சப்பை நோய்", "பிக்யூ"],
  },
  today: ["இன்று", "இன்னைக்கு"],
  yesterday: ["நேற்று", "நேத்து"],
  ambiguousDay: [],
  pastMarkers: [],
  dayBefore: ["முந்தாநாள்"],
  daysAgo: ["நாட்களுக்கு முன்", "நாள் முன்"],
  negAfter: ["இல்லை", "இல்ல"],
  negBefore: [],
  uncertain: ["ஒருவேளை", "தெரியவில்லை"],
};

const TE: Lexicon = {
  types: {
    vaccination: ["టీకా", "ఇంజెక్షన్", "సూది"],
    deworming: ["నులిపురుగు", "పురుగుల మందు"],
    illness: ["జబ్బు", "జ్వరం", "తక్కువ తిం", "తినడం లేదు", "నీరసం"],
    breeding: ["గర్భ", "చూడి", "ఎదకు", "కృత్రిమ గర్భధారణ"],
  },
  vaccines: {
    fmd: ["గాలికుంటు", "ఎఫ్ఎండి"],
    hs: ["గొంతువాపు", "గురక", "హెచ్ఎస్"],
    bq: ["జబ్బవాపు", "బిక్యూ"],
  },
  today: ["ఈరోజు", "ఈ రోజు", "ఇవాళ"],
  yesterday: ["నిన్న"],
  ambiguousDay: [],
  pastMarkers: [],
  dayBefore: ["మొన్న"],
  daysAgo: ["రోజుల క్రితం"],
  negAfter: ["లేదు", "లేదా", "కాదు"],
  negBefore: [],
  uncertain: ["బహుశా", "తెలియదు"],
};

const KN: Lexicon = {
  types: {
    vaccination: ["ಲಸಿಕೆ", "ಚುಚ್ಚುಮದ್ದು", "ಇಂಜೆಕ್ಷನ್"],
    deworming: ["ಜಂತುಹುಳು", "ಹುಳುವಿನ ಔಷಧಿ"],
    illness: ["ಕಾಯಿಲೆ", "ಜ್ವರ", "ಕಡಿಮೆ ತಿನ್", "ತಿನ್ನುತ್ತಿಲ್ಲ", "ಸುಸ್ತು"],
    breeding: ["ಗರ್ಭ", "ಬೆದೆ", "ಕೃತಕ ಗರ್ಭಧಾರಣೆ"],
  },
  vaccines: {
    fmd: ["ಕಾಲುಬಾಯಿ", "ಕಾಲು ಬಾಯಿ", "ಎಫ್ಎಂಡಿ"],
    hs: ["ಗಂಟಲುಬೇನೆ", "ಗಳಲೆ", "ಎಚ್ಎಸ್"],
    bq: ["ಚಪ್ಪೆರೋಗ", "ಬಿಕ್ಯೂ"],
  },
  today: ["ಇಂದು", "ಇವತ್ತು"],
  yesterday: ["ನಿನ್ನೆ"],
  ambiguousDay: [],
  pastMarkers: [],
  dayBefore: ["ಮೊನ್ನೆ"],
  daysAgo: ["ದಿನಗಳ ಹಿಂದೆ", "ದಿನ ಹಿಂದೆ"],
  negAfter: ["ಇಲ್ಲ"],
  negBefore: [],
  uncertain: ["ಬಹುಶಃ", "ಗೊತ್ತಿಲ್ಲ"],
};

export const LEXICONS: Record<Lang, Lexicon> = { en: EN, hi: HI, mr: MR, gu: GU, pa: PA, bn: BN, ta: TA, te: TE, kn: KN };

/** English (incl. romanised Hindi) is always checked too: people code-switch. */
export function lexiconsFor(lang: Lang): Lexicon[] {
  return lang === "en" ? [EN] : [LEXICONS[lang], EN];
}
