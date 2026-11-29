/**
 * WS4 strings: editable transcript, clarification prompts, voice capability note.
 * English is canonical; other languages are a FIRST-PASS translation pending
 * native-speaker review.
 */
import type { Lang } from "../strings";

export const voiceEn = {
  "voice.editLabel": "What I heard — you can correct it",
  "voice.clar.type": "I heard more than one event. Tap the one you want to save.",
  "voice.clar.negated": "You said “no” to: {list}. That will not be saved.",
  "voice.clar.uncertain": "You sounded unsure. Please check before saving.",
  "voice.clar.date": "Did you mean yesterday? Only things that already happened can be saved.",
  "voice.clar.dateYesterday": "Yes, yesterday",
  "voice.clar.dateFuture": "No — it hasn't happened yet",
  "voice.clar.vaccine": "Which vaccine? I couldn't tell from your words.",
  "voice.notYet": "Save it after it happens.",
  "voice.otherDate": "Or pick another date",
  "voice.untested": "Voice in this language is not yet tested on phones — check what was understood, or just tap the buttons.",
  "voice.fromWords": "heard",
} as const;

type K = keyof typeof voiceEn;

export const voiceExt2: Partial<Record<Lang, Partial<Record<K, string>>>> = {
  hi: {
    "voice.editLabel": "मैंने यह सुना — आप सुधार सकते हैं", "voice.clar.type": "मैंने एक से ज़्यादा घटना सुनी। जो सहेजनी है उसे दबाएँ।",
    "voice.clar.negated": "आपने इनके लिए “नहीं” कहा: {list}। यह सहेजा नहीं जाएगा।", "voice.clar.uncertain": "आप पक्के नहीं लगे। सहेजने से पहले जाँच लें।",
    "voice.clar.date": "क्या आपका मतलब बीता हुआ कल था? सिर्फ़ हो चुकी बातें सहेजी जा सकती हैं।", "voice.clar.dateYesterday": "हाँ, बीता कल",
    "voice.clar.dateFuture": "नहीं — अभी हुआ नहीं", "voice.clar.vaccine": "कौन सा टीका? आपके शब्दों से पता नहीं चला।",
    "voice.notYet": "होने के बाद सहेजें।", "voice.otherDate": "या कोई और तारीख चुनें",
    "voice.untested": "इस भाषा में आवाज़ अभी फ़ोन पर जाँची नहीं गई — जो समझा गया उसे जाँचें, या बस बटन दबाएँ।", "voice.fromWords": "सुना",
  },
  mr: {
    "voice.editLabel": "मी हे ऐकले — तुम्ही दुरुस्त करू शकता", "voice.clar.type": "मी एकापेक्षा जास्त घटना ऐकल्या. जी जतन करायची ती दाबा.",
    "voice.clar.negated": "तुम्ही यांना “नाही” म्हणालात: {list}. हे जतन होणार नाही.", "voice.clar.uncertain": "तुम्हाला खात्री वाटली नाही. जतन करण्यापूर्वी तपासा.",
    "voice.clar.date": "तुम्हाला काल म्हणायचे होते का? फक्त घडून गेलेले जतन करता येते.", "voice.clar.dateYesterday": "हो, काल",
    "voice.clar.dateFuture": "नाही — अजून घडले नाही", "voice.clar.vaccine": "कोणती लस? तुमच्या शब्दांवरून समजले नाही.",
    "voice.notYet": "घडल्यानंतर जतन करा.", "voice.otherDate": "किंवा दुसरी तारीख निवडा",
    "voice.untested": "या भाषेतील आवाज अजून फोनवर तपासलेला नाही — समजलेले तपासा, किंवा फक्त बटणे दाबा.", "voice.fromWords": "ऐकले",
  },
  gu: {
    "voice.editLabel": "મેં આ સાંભળ્યું — તમે સુધારી શકો", "voice.clar.type": "મેં એકથી વધુ ઘટના સાંભળી. જે સાચવવી હોય તે દબાવો.",
    "voice.clar.negated": "તમે આ માટે “ના” કહ્યું: {list}. તે સાચવાશે નહીં.", "voice.clar.uncertain": "તમે ખાતરીપૂર્વક ન લાગ્યા. સાચવતા પહેલાં તપાસો.",
    "voice.clar.date": "શું તમારો મતલબ ગઈકાલ હતો? ફક્ત બની ગયેલું જ સાચવી શકાય.", "voice.clar.dateYesterday": "હા, ગઈકાલે",
    "voice.clar.dateFuture": "ના — હજી બન્યું નથી", "voice.clar.vaccine": "કઈ રસી? તમારા શબ્દોથી ખબર ન પડી.",
    "voice.notYet": "બન્યા પછી સાચવો.", "voice.otherDate": "અથવા બીજી તારીખ પસંદ કરો",
    "voice.untested": "આ ભાષામાં અવાજ હજી ફોન પર ચકાસાયો નથી — સમજાયેલું તપાસો, અથવા ફક્ત બટન દબાવો.", "voice.fromWords": "સાંભળ્યું",
  },
  pa: {
    "voice.editLabel": "ਮੈਂ ਇਹ ਸੁਣਿਆ — ਤੁਸੀਂ ਠੀਕ ਕਰ ਸਕਦੇ ਹੋ", "voice.clar.type": "ਮੈਂ ਇੱਕ ਤੋਂ ਵੱਧ ਘਟਨਾ ਸੁਣੀ। ਜੋ ਸੰਭਾਲਣੀ ਹੈ ਉਹ ਦਬਾਓ।",
    "voice.clar.negated": "ਤੁਸੀਂ ਇਨ੍ਹਾਂ ਲਈ “ਨਹੀਂ” ਕਿਹਾ: {list}। ਇਹ ਸੰਭਾਲਿਆ ਨਹੀਂ ਜਾਵੇਗਾ।", "voice.clar.uncertain": "ਤੁਸੀਂ ਪੱਕੇ ਨਹੀਂ ਲੱਗੇ। ਸੰਭਾਲਣ ਤੋਂ ਪਹਿਲਾਂ ਜਾਂਚੋ।",
    "voice.clar.date": "ਕੀ ਤੁਹਾਡਾ ਮਤਲਬ ਬੀਤਿਆ ਕੱਲ੍ਹ ਸੀ? ਸਿਰਫ਼ ਹੋ ਚੁੱਕੀਆਂ ਗੱਲਾਂ ਸੰਭਾਲੀਆਂ ਜਾ ਸਕਦੀਆਂ ਹਨ।", "voice.clar.dateYesterday": "ਹਾਂ, ਬੀਤਿਆ ਕੱਲ੍ਹ",
    "voice.clar.dateFuture": "ਨਹੀਂ — ਅਜੇ ਹੋਇਆ ਨਹੀਂ", "voice.clar.vaccine": "ਕਿਹੜਾ ਟੀਕਾ? ਤੁਹਾਡੇ ਸ਼ਬਦਾਂ ਤੋਂ ਪਤਾ ਨਹੀਂ ਲੱਗਾ।",
    "voice.notYet": "ਹੋਣ ਤੋਂ ਬਾਅਦ ਸੰਭਾਲੋ।", "voice.otherDate": "ਜਾਂ ਹੋਰ ਤਾਰੀਖ ਚੁਣੋ",
    "voice.untested": "ਇਸ ਭਾਸ਼ਾ ਵਿੱਚ ਆਵਾਜ਼ ਅਜੇ ਫ਼ੋਨ 'ਤੇ ਜਾਂਚੀ ਨਹੀਂ ਗਈ — ਜੋ ਸਮਝਿਆ ਗਿਆ ਉਹ ਜਾਂਚੋ, ਜਾਂ ਸਿਰਫ਼ ਬਟਨ ਦਬਾਓ।", "voice.fromWords": "ਸੁਣਿਆ",
  },
  bn: {
    "voice.editLabel": "আমি এটা শুনেছি — আপনি ঠিক করতে পারেন", "voice.clar.type": "আমি একাধিক ঘটনা শুনেছি। যেটা সংরক্ষণ করবেন সেটা চাপুন।",
    "voice.clar.negated": "আপনি এগুলোর জন্য “না” বলেছেন: {list}। এটা সংরক্ষণ হবে না।", "voice.clar.uncertain": "আপনাকে নিশ্চিত মনে হয়নি। সংরক্ষণের আগে দেখে নিন।",
    "voice.clar.date": "আপনি কি গতকাল বোঝাতে চেয়েছেন? শুধু ঘটে যাওয়া বিষয়ই সংরক্ষণ করা যায়।", "voice.clar.dateYesterday": "হ্যাঁ, গতকাল",
    "voice.clar.dateFuture": "না — এখনও ঘটেনি", "voice.clar.vaccine": "কোন টিকা? আপনার কথা থেকে বোঝা যায়নি।",
    "voice.notYet": "ঘটার পরে সংরক্ষণ করুন।", "voice.otherDate": "অথবা অন্য তারিখ বেছে নিন",
    "voice.untested": "এই ভাষায় ভয়েস এখনও ফোনে পরীক্ষা হয়নি — যা বোঝা গেছে তা দেখে নিন, অথবা শুধু বোতাম চাপুন।", "voice.fromWords": "শোনা",
  },
  ta: {
    "voice.editLabel": "நான் கேட்டது — நீங்கள் திருத்தலாம்", "voice.clar.type": "ஒன்றுக்கு மேற்பட்ட நிகழ்வுகள் கேட்டன. சேமிக்க வேண்டியதைத் தட்டவும்.",
    "voice.clar.negated": "இவற்றுக்கு “இல்லை” என்றீர்கள்: {list}. அது சேமிக்கப்படாது.", "voice.clar.uncertain": "நீங்கள் உறுதியாக இல்லை போல் தெரிகிறது. சேமிக்கும் முன் சரிபார்க்கவும்.",
    "voice.clar.date": "நேற்று என்று சொன்னீர்களா? நடந்து முடிந்தவை மட்டுமே சேமிக்கப்படும்.", "voice.clar.dateYesterday": "ஆம், நேற்று",
    "voice.clar.dateFuture": "இல்லை — இன்னும் நடக்கவில்லை", "voice.clar.vaccine": "எந்த தடுப்பூசி? உங்கள் சொற்களிலிருந்து தெரியவில்லை.",
    "voice.notYet": "நடந்த பிறகு சேமிக்கவும்.", "voice.otherDate": "அல்லது வேறு தேதியைத் தேர்ந்தெடுக்கவும்",
    "voice.untested": "இந்த மொழியில் குரல் இன்னும் தொலைபேசியில் சோதிக்கப்படவில்லை — புரிந்துகொண்டதைச் சரிபார்க்கவும், அல்லது பொத்தான்களைத் தட்டவும்.", "voice.fromWords": "கேட்டது",
  },
  te: {
    "voice.editLabel": "నేను ఇది విన్నాను — మీరు సరిదిద్దవచ్చు", "voice.clar.type": "నేను ఒకటి కంటే ఎక్కువ సంఘటనలు విన్నాను. సేవ్ చేయాల్సినది నొక్కండి.",
    "voice.clar.negated": "వీటికి మీరు “లేదు” అన్నారు: {list}. అది సేవ్ కాదు.", "voice.clar.uncertain": "మీకు ఖచ్చితంగా తెలియనట్లు ఉంది. సేవ్ చేసే ముందు సరిచూడండి.",
    "voice.clar.date": "మీ ఉద్దేశం నిన్నా? జరిగిపోయినవి మాత్రమే సేవ్ చేయవచ్చు.", "voice.clar.dateYesterday": "అవును, నిన్న",
    "voice.clar.dateFuture": "కాదు — ఇంకా జరగలేదు", "voice.clar.vaccine": "ఏ టీకా? మీ మాటల నుండి తెలియలేదు.",
    "voice.notYet": "జరిగిన తర్వాత సేవ్ చేయండి.", "voice.otherDate": "లేదా వేరే తేదీ ఎంచుకోండి",
    "voice.untested": "ఈ భాషలో వాయిస్ ఇంకా ఫోన్‌లో పరీక్షించలేదు — అర్థమైనది సరిచూడండి, లేదా బటన్లు నొక్కండి.", "voice.fromWords": "విన్నది",
  },
  kn: {
    "voice.editLabel": "ನಾನು ಇದನ್ನು ಕೇಳಿದೆ — ನೀವು ಸರಿಪಡಿಸಬಹುದು", "voice.clar.type": "ಒಂದಕ್ಕಿಂತ ಹೆಚ್ಚು ಘಟನೆ ಕೇಳಿಸಿತು. ಉಳಿಸಬೇಕಾದುದನ್ನು ಒತ್ತಿ.",
    "voice.clar.negated": "ಇವುಗಳಿಗೆ ನೀವು “ಇಲ್ಲ” ಎಂದಿರಿ: {list}. ಅದು ಉಳಿಸಲ್ಪಡುವುದಿಲ್ಲ.", "voice.clar.uncertain": "ನಿಮಗೆ ಖಚಿತವಿಲ್ಲದಂತೆ ತೋರುತ್ತದೆ. ಉಳಿಸುವ ಮೊದಲು ಪರಿಶೀಲಿಸಿ.",
    "voice.clar.date": "ನಿಮ್ಮ ಅರ್ಥ ನಿನ್ನೆಯೇ? ಈಗಾಗಲೇ ನಡೆದದ್ದನ್ನು ಮಾತ್ರ ಉಳಿಸಬಹುದು.", "voice.clar.dateYesterday": "ಹೌದು, ನಿನ್ನೆ",
    "voice.clar.dateFuture": "ಇಲ್ಲ — ಇನ್ನೂ ನಡೆದಿಲ್ಲ", "voice.clar.vaccine": "ಯಾವ ಲಸಿಕೆ? ನಿಮ್ಮ ಮಾತಿನಿಂದ ತಿಳಿಯಲಿಲ್ಲ.",
    "voice.notYet": "ನಡೆದ ನಂತರ ಉಳಿಸಿ.", "voice.otherDate": "ಅಥವಾ ಬೇರೆ ದಿನಾಂಕ ಆರಿಸಿ",
    "voice.untested": "ಈ ಭಾಷೆಯಲ್ಲಿ ಧ್ವನಿ ಇನ್ನೂ ಫೋನ್‌ನಲ್ಲಿ ಪರೀಕ್ಷಿಸಿಲ್ಲ — ಅರ್ಥವಾದುದನ್ನು ಪರಿಶೀಲಿಸಿ, ಅಥವಾ ಬಟನ್ ಒತ್ತಿ.", "voice.fromWords": "ಕೇಳಿದ್ದು",
  },
};
