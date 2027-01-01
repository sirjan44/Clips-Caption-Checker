"""The Nepali wording. Results are always saved in English and translated when they are shown.

UI holds the fixed texts of the page and the report; {0}, {1} are filled in. MESSAGES holds the
sentences the checks write: a pattern for the English, and the Nepali for it. Caption words, names
and the suggested word are never translated. To improve a translation, change only the right side."""
import re

UI = {
    # clip list and buttons
    "Settings": "सेटिङ",
    "Add clips": "क्लिप थप्नुहोस्",
    "Add folder": "फोल्डर थप्नुहोस्",
    "Clips": "क्लिपहरू",
    "Glossary": "शब्दसूची",
    "Main": "मुख्य",
    "Edit": "सम्पादन",
    "Check clips": "क्लिप जाँच्नुहोस्",
    "Check all again": "सबै फेरि जाँच्नुहोस्",
    "Stop": "रोक्नुहोस्",
    "Fix list": "सच्याउने सूची",
    "Open report": "रिपोर्ट खोल्नुहोस्",
    "Press Stop first": "पहिले “रोक्नुहोस्” थिच्नुहोस्",
    "Remove every clip from the list": "सूचीबाट सबै क्लिप हटाउनुहोस्",
    "Remove from the list": "सूचीबाट हटाउनुहोस्",
    "Remove {0} from the list": "{0} सूचीबाट हटाउनुहोस्",
    "Developed by Sirjan44": "निर्माता: Sirjan44",
    "Language": "भाषा",
    "Stopping…": "रोक्दै…",
    "Waiting": "पालो कुर्दै",
    "Not checked yet": "अझै जाँचिएको छैन",
    "{0} problem": "{0} समस्या",
    "{0} problems": "{0} समस्या",
    "{0} to fix": "{0} सच्याउनुपर्ने",
    "Reviewed": "हेरिसकियो",
    "{0} to review": "{0} हेर्नुपर्ने",
    "A check failed": "एउटा जाँच चलेन",
    "Ready": "तयार छ",
    # one clip
    "The result shows here when the check is done.": "जाँच सकिएपछि नतिजा यहाँ देखिन्छ।",
    "This clip has not been checked yet.": "यो क्लिप अझै जाँचिएको छैन।",
    "Check this clip": "यो क्लिप जाँच्नुहोस्",
    "The video is no longer where it was, so it can't be played. The screenshots still work.":
        "भिडियो पहिलेको ठाउँमा छैन, त्यसैले चलाउन मिल्दैन। स्क्रिनसट भने हेर्न मिल्छ।",
    "Did not run: {0}. Reason: {1}. Mistakes this would find may be missing.":
        "यी जाँच चलेनन्: {0}। कारण: {1}। यसले भेट्टाउने गल्ती छुटेका हुन सक्छन्।",
    "Skipped: {0}. Reason: {1}.": "यी जाँच छोडिए: {0}। कारण: {1}।",
    "Problems": "समस्याहरू",
    "None found.": "केही भेटिएन।",
    "Needs review": "हेर्नुपर्ने",
    "Nothing to review.": "हेर्नुपर्ने केही छैन।",
    "Problem.": "समस्या।",
    "Needs review.": "हेर्नुपर्ने।",
    "Checks": "जाँचहरू",
    "Ran": "चल्यो",
    "Did not run": "चलेन",
    "Skipped": "छोडियो",
    "{0} captions read in {1} seconds. {2} glossary.": "{1} सेकेन्डमा {0} क्याप्सन पढियो। शब्दसूची: {2}।",
    "Times are seconds:frames.": "समय सेकेन्ड:फ्रेममा छ।",
    "Times are seconds:frames at {0} per second.": "समय सेकेन्ड:फ्रेममा छ, प्रति सेकेन्ड {0} फ्रेम।",
    "Play this part": "यो भाग चलाउनुहोस्",
    "Frame showing the caption": "क्याप्सन देखिने फ्रेम",
    "The video file is missing.": "भिडियो फाइल भेटिएन।",
    "This browser can't play this kind of video, so screenshots are shown.":
        "यो ब्राउजरले यस्तो भिडियो चलाउन सक्दैन, त्यसैले स्क्रिनसट देखाइएको छ।",
    "Show this moment": "यो क्षण देखाउनुहोस्",
    "{0} to {1}": "{0} देखि {1}",
    "Possibly meant:": "सायद यो हुनुपर्ने:",
    "Real typo": "साँच्चैको गल्ती",
    "Not a typo": "गल्ती होइन",
    "Add to glossary": "शब्दसूचीमा थप्नुहोस्",
    # windows and short messages
    "Clips Caption Checker isn't running. Start it again, then reload this page.":
        "Clips Caption Checker चलिरहेको छैन। फेरि सुरु गर्नुहोस्, अनि यो पृष्ठ रिलोड गर्नुहोस्।",
    "Clips Caption Checker isn't running. Start it again and this page will carry on.":
        "Clips Caption Checker चलिरहेको छैन। फेरि सुरु गर्नुहोस्, यो पृष्ठ आफैँ अगाडि बढ्छ।",
    "Reloading the page.": "पृष्ठ रिलोड हुँदै छ।",
    "This goes into the {0} glossary. Spell it the way captions should show it.":
        "यो {0} शब्दसूचीमा थपिन्छ। क्याप्सनमा जसरी देखिनुपर्छ, त्यसरी नै लेख्नुहोस्।",
    "Add": "थप्नुहोस्",
    "Added “{0}”. It counts from the next check.": "“{0}” थपियो। अर्को जाँचदेखि लागू हुन्छ।",
    "All clips cleared.": "सबै क्लिप हटाइए।",
    "Choose in the window that opens.": "खुल्ने विन्डोमा छान्नुहोस्।",
    "{0} caption you marked as a real typo.": "तपाईंले साँच्चैको गल्ती भनेको {0} क्याप्सन।",
    "{0} captions you marked as a real typo.": "तपाईंले साँच्चैको गल्ती भनेका {0} क्याप्सन।",
    "Mark flags as “Real typo” and they appear here.": "“साँच्चैको गल्ती” थिचेका कुरा यहाँ देखिन्छन्।",
    "{0} flag not answered yet.": "{0} वटाको जवाफ दिन बाँकी छ।",
    "{0} flags not answered yet.": "{0} वटाको जवाफ दिन बाँकी छ।",
    "Copied.": "कपी भयो।",
    "Your answers so far: {0} of {1} problems and {2} of {3} review items were real typos.":
        "अहिलेसम्मका तपाईंका जवाफ: {1} मध्ये {0} समस्या र हेर्नुपर्ने {3} मध्ये {2} साँच्चैका गल्ती थिए।",
    "Mark flags as “Real typo” or “Not a typo” to see here how accurate the checks are.":
        "जाँच कति सही छ भनेर यहाँ हेर्न “साँच्चैको गल्ती” वा “गल्ती होइन” थिच्दै जानुहोस्।",
    "{0} glossary": "{0} शब्दसूची",
    "Saved. It counts from the next check.": "सेभ भयो। अर्को जाँचदेखि लागू हुन्छ।",
    "New glossary": "नयाँ शब्दसूची",
    "For example, the client's name.": "जस्तै, क्लाइन्टको नाम।",
    "Create": "बनाउनुहोस्",
    "There were no videos in what you dropped.": "तपाईंले छोडेका फाइलमा भिडियो थिएन।",
    "Copying {0} ({1} of {2})…": "{0} कपी हुँदै ({2} मध्ये {1})…",
    "Added {0} clip.": "{0} क्लिप थपियो।",
    "Added {0} clips.": "{0} क्लिप थपिए।",
    "Language checker": "भाषा जाँच्ने प्रणाली",
    "Ollama (on this computer)": "Ollama (यही कम्प्युटरमा)",
    "Claude (sends text to Anthropic)": "Claude (Anthropic लाई पाठ पठाउँछ)",
    "None": "कुनै पनि होइन",
    "Compare captions with the audio": "क्याप्सनलाई आवाजसँग दाँज्नुहोस्",
    "Changes apply to the next check.": "परिवर्तन अर्को जाँचदेखि लागू हुन्छ।",
    "Close": "बन्द गर्नुहोस्",
    "Brand and people's names, one per line, spelled the way captions should show them":
        "ब्रान्ड र मानिसका नाम, हरेक लाइनमा एउटा, क्याप्सनमा देखिनुपर्ने हिज्जेमा",
    "Cancel": "रद्द गर्नुहोस्",
    "Save": "सेभ गर्नुहोस्",
    "Copy": "कपी गर्नुहोस्",
    "Clear all clips?": "सबै क्लिप हटाउने?",
    "This removes every clip from the list, with its results and your answers. Your own videos and the saved reports stay where they are.":
        "यसले सूचीबाट सबै क्लिप, तिनका नतिजा र तपाईंका जवाफ हटाउँछ। तपाईंका आफ्नै भिडियो र सेभ भएका रिपोर्ट जहाँको त्यहीँ रहन्छन्।",
    "Drop clips to add them": "थप्न क्लिप यहाँ छोड्नुहोस्",
    "Choose clips": "क्लिप छान्नुहोस्",
    "Choose a folder of clips": "क्लिप भएको फोल्डर छान्नुहोस्",
    # clip list, batch, viewer and issue panel
    "Clear all": "सबै हटाउनुहोस्",
    "Hide the clip list": "क्लिप सूची लुकाउनुहोस्",
    "Show the clip list": "क्लिप सूची देखाउनुहोस्",
    "Hide the issue panel": "समस्याको प्यानल लुकाउनुहोस्",
    "Show the issue panel": "समस्याको प्यानल देखाउनुहोस्",
    "Width of the clip list": "क्लिप सूचीको चौडाइ",
    "Width of the issue panel": "समस्याको प्यानलको चौडाइ",
    "Edit glossary": "शब्दसूची सम्पादन गर्नुहोस्",
    "Export fix list": "सच्याउने सूची निकाल्नुहोस्",
    "Save as file": "फाइलमा सेभ गर्नुहोस्",
    "Saved to your downloads folder.": "तपाईंको डाउनलोड फोल्डरमा सेभ भयो।",
    "Keyboard shortcuts": "किबोर्ड सर्टकट",
    "Next issue": "अर्को समस्या",
    "Previous issue": "अघिल्लो समस्या",
    "Mark as a real typo": "साँच्चैको गल्ती भनी चिन्ह लगाउनुहोस्",
    "Mark as not a typo": "गल्ती होइन भनी चिन्ह लगाउनुहोस्",
    "Show or hide the clip list": "क्लिप सूची देखाउनुहोस् वा लुकाउनुहोस्",
    "Show or hide the issue panel": "समस्याको प्यानल देखाउनुहोस् वा लुकाउनुहोस्",
    "Not running": "चलिरहेको छैन",
    "Processing": "जाँचिँदै",
    "Complete": "सकियो",
    "{0} clip": "{0} क्लिप",
    "{0} clips": "{0} क्लिप",
    "{0} issue": "{0} समस्या",
    "{0} issues": "{0} समस्या",
    "Failed": "असफल",
    "No issues": "समस्या छैन",
    "Remove this clip?": "यो क्लिप हटाउने?",
    "Your answers for {0} will be lost. The video itself stays where it is.": "{0} का लागि तपाईंले दिएका जवाफ हराउनेछन्। भिडियो भने जहाँको त्यहीँ रहन्छ।",
    "Remove": "हटाउनुहोस्",
    "Overall progress": "कुल प्रगति",
    "{0} of {1} clips done": "{1} मध्ये {0} क्लिप सकियो",
    "Stopped": "रोकियो",
    "Check complete": "जाँच सकियो",
    "{0} clip checked": "{0} क्लिप जाँचियो",
    "{0} clips checked": "{0} क्लिप जाँचियो",
    "{0} failed": "{0} असफल",
    "Hide this summary": "यो सारांश लुकाउनुहोस्",
    "Quick start guide": "छिटो सुरु गर्ने तरिका",
    "Detect caption errors by comparing on-screen text with spoken audio.": "स्क्रिनमा देखिने क्याप्सनलाई बोलिएको आवाजसँग दाँजेर गल्ती पत्ता लगाउनुहोस्।",
    "Your original videos remain untouched.": "तपाईंका मूल भिडियो जस्ताको तस्तै रहन्छन्।",
    "How it works": "यसले कसरी काम गर्छ",
    "Upload files or drag and drop.": "फाइल छान्नुहोस् वा तानेर छोड्नुहोस्।",
    "Select glossary": "शब्दसूची छान्नुहोस्",
    "Protect names and brand spellings.": "नाम र ब्रान्डको हिज्जे सुरक्षित राख्नुहोस्।",
    "Run caption check": "क्याप्सन जाँच चलाउनुहोस्",
    "Scan for potential typos.": "सम्भावित गल्ती खोज्नुहोस्।",
    "Review issues": "समस्या हेर्नुहोस्",
    "Confirm or dismiss flagged errors.": "देखाइएका गल्ती हुन् कि होइनन् छान्नुहोस्।",
    "Export results": "नतिजा निकाल्नुहोस्",
    "Save typos with timestamps.": "गल्तीहरू समयसहित सेभ गर्नुहोस्।",
    "Tips for better results": "राम्रो नतिजाका लागि सुझाव",
    "Use clips with clear audio and readable captions.": "आवाज प्रस्ट र क्याप्सन पढ्न सकिने क्लिप प्रयोग गर्नुहोस्।",
    "Add guest names, brand names, and industry terms to your glossary.": "पाहुनाका नाम, ब्रान्डका नाम र पेसागत शब्द शब्दसूचीमा थप्नुहोस्।",
    "Review flagged errors before exporting.": "निकाल्नुअघि देखाइएका गल्ती हेर्नुहोस्।",
    "Keep your glossary updated for better accuracy.": "अझ सही नतिजाका लागि शब्दसूची अद्यावधिक राख्नुहोस्।",
    "Open an issue": "Issue खोल्नुहोस्",
    "Need help?": "मद्दत चाहियो?",
    "For any issues, questions, or suggestions, please open an issue on GitHub.": "कुनै समस्या, प्रश्न वा सुझाव भए GitHub मा issue खोल्नुहोस्।",
    "Welcome": "स्वागत छ",
    "Add your first clip": "पहिलो क्लिप थप्नुहोस्",
    "Drag and drop videos here to check your captions.": "क्याप्सन जाँच्न भिडियो तानेर यहाँ छोड्नुहोस्।",
    "Browse videos": "भिडियो छान्नुहोस्",
    "Files stay on your device": "फाइलहरू तपाईंकै कम्प्युटरमा रहन्छन्",
    "Check again": "फेरि जाँच्नुहोस्",
    "The video has changed since this check. Press Check again for a fresh result.": "यो जाँचपछि भिडियो बदलिएको छ। नयाँ नतिजाका लागि “फेरि जाँच्नुहोस्” थिच्नुहोस्।",
    "This browser can't show this video.": "यो ब्राउजरले यो भिडियो देखाउन सक्दैन।",
    "Issues along the clip. Click to jump.": "क्लिपभरिका समस्या। त्यहाँ जान क्लिक गर्नुहोस्।",
    "{0} not checked, {1} to {2}.": "{0} जाँचिएको छैन, {1} देखि {2}।",
    "Disclaimer": "अस्वीकरण (disclaimer)",
    "Branded outro": "ब्रान्डको अन्तिम दृश्य (outro)",
    "Issues": "समस्या",
    "Captions": "क्याप्सन",
    "No issues found in {0} captions.": "{0} क्याप्सनमा कुनै समस्या भेटिएन।",
    "Every issue is answered.": "सबै समस्याको जवाफ दिइसकियो।",
    "Nothing here.": "यहाँ केही छैन।",
    "All": "सबै",
    "Unanswered": "जवाफ बाँकी",
    "{0} of {1} answered": "{1} मध्ये {0} को जवाफ दिइयो",
    # report only
    "{0} problems, {1} to review, {2} captions read. Checked {3}. The video was not changed.":
        "{0} समस्या, {1} हेर्नुपर्ने, {2} क्याप्सन पढियो। जाँचिएको समय: {3}। भिडियो परिवर्तन गरिएको छैन।",
    "{0} did not run.": "{0}: यो जाँच चलेन।",
    "Mistakes this check would find may be missing from this report.": "यो जाँचले भेट्टाउने गल्ती यस रिपोर्टमा छुटेका हुन सक्छन्।",
    "{0} was skipped:": "{0}: यो जाँच छोडियो।",
    "Times are seconds:frames at {0} frames per second, as in the editing timeline.":
        "समय सेकेन्ड:फ्रेममा छ (प्रति सेकेन्ड {0} फ्रेम), सम्पादनको टाइमलाइनमा जस्तै।",
    "Every caption read": "पढिएका सबै क्याप्सन",
    "Time": "समय",
    "Shown": "देखिएको",
    "Notes": "टिप्पणी",
    "Problem": "समस्या",
    "Audio differences not flagged": "आवाजमा फरक तर गल्ती नमानिएका",
    "The audio sounded different here, but the caption was judged fine.": "यहाँ आवाज फरक सुनियो, तर क्याप्सन ठीक मानियो।",
    "Audio": "आवाज",
    "Reason": "कारण",
    "What the audio says": "आवाजमा भनिएको कुरा",
    "Check": "जाँच",
    "Result": "नतिजा",
    "Details": "विवरण",
    "{0} marked as real typos, {1} as not typos, {2} not answered.": "{0} साँच्चैका गल्ती, {1} गल्ती होइनन्, {2} को जवाफ बाँकी।",
    "Took {0} seconds.": "{0} सेकेन्ड लाग्यो।",
    "(nothing)": "(केही छैन)",
    "(nothing shown)": "(केही देखिएन)",
    "spelling": "हिज्जे",
    "repeated words": "दोहोरिएका शब्द",
    "punctuation": "विराम चिह्न",
    "numbers": "अङ्क र रकम",
    "name": "नाम",
    "audio": "आवाज",
    "wording": "शब्द छनोट",
}

# The language model writes its reasons in its own English words, which can't be translated reliably.
# These stand in for them; the page shows the original when the mouse is over the text.
LOOK = "भाषा जाँचका अनुसार यो ठाउँ हेर्नुपर्छ।"
WRONG = "भाषा जाँचका अनुसार यहाँको शब्द वा वाक्य मिलेको देखिँदैन।"
FINE = "भाषा जाँचका अनुसार क्याप्सन ठीक छ।"

Q = "“(.+?)”"
NO_VIDEO = r"(.+?) is not a video this app can open\."
MESSAGES = [(re.compile(p + r"(?=\s|$)", re.S), t) for p, t in [
    # spelling
    (Q + r" is not in the dictionary or glossary\.", r"“\1” शब्दकोश वा शब्दसूचीमा छैन।"),
    (Q + r" looks like two words joined together\.", r"“\1” मा दुई शब्द जोडिएका जस्तो देखिन्छ।"),
    (r"There is no visible space between the letters on screen\.", "स्क्रिनमा अक्षरहरूको बीचमा खाली ठाउँ देखिँदैन।"),
    (r"The letters were hard to read: other readings were \.", "अक्षर पढ्न गाह्रो थियो।"),
    (r"The letters were hard to read: other readings were ((?:“[^”]*”(?:, )?)+)\.", r"अक्षर पढ्न गाह्रो थियो। अरू पटक यस्तो पढियो: \1।"),
    (r"The background hid the gaps between letters, so the space may be there\.",
     "पृष्ठभूमिले अक्षरबीचको खाली ठाउँ छोपेको छ, त्यसैले खाली ठाउँ हुन पनि सक्छ।"),
    (r"The background hides the gap between the letters, so a space may be there\.",
     "पृष्ठभूमिले अक्षरबीचको खाली ठाउँ छोपेको छ, त्यसैले खाली ठाउँ हुन पनि सक्छ।"),
    (r"The background hides the gap between the letters, and the caption is too narrow for a space\.",
     "पृष्ठभूमिले अक्षरबीचको भाग छोपेको छ, र क्याप्सनको चौडाइमा खाली ठाउँ अटाउने देखिँदैन।"),
    # repeats
    (Q + r" appears (\d+) times in a row across captions\.", r"“\1” एकपछि अर्को क्याप्सनमा लगातार \2 पटक दोहोरिएको छ।"),
    (Q + r" appears (\d+) times in a row\.", r"“\1” लगातार \2 पटक दोहोरिएको छ।"),
    (r"This can be correct English\.", "अङ्ग्रेजीमा यो सही पनि हुन सक्छ।"),
    (r"The speaker also says it this many times, but stutters are not captioned\.",
     "बोलीमा पनि यो यति नै पटक दोहोरिएको छ, तर अड्किएर दोहोरिएका शब्द क्याप्सनमा राखिँदैन।"),
    # punctuation
    (r"There is a full stop after " + Q + r"\. Captions should not have full stops\.",
     r"“\1” पछि पूर्णविराम (.) छ। क्याप्सनमा पूर्णविराम हुनु हुँदैन।"),
    (r"It was hard to see, so check the screenshot\.", "यो प्रस्ट देखिएन, त्यसैले स्क्रिनसट हेर्नुहोस्।"),
    (r"This sounds like a question, but there is no question mark after " + Q + r"\.",
     r"यो प्रश्न जस्तो सुनिन्छ, तर “\1” पछि प्रश्नचिह्न (?) छैन।"),
    (r"Only one of the two question checks thought so\.", "प्रश्न पत्ता लगाउने दुईमध्ये एउटा जाँचले मात्र यस्तो मानेको हो।"),
    # numbers and money
    (r"The audio says dollars here, so " + Q + r" should be " + Q + r"\.", r"आवाजमा डलर भनिएको छ, त्यसैले “\1” को सट्टा “\2” हुनुपर्छ।"),
    (Q + r" should be written in numbers: " + Q + r"\.", r"“\1” अङ्कमा लेख्नुपर्छ: “\2”।"),
    (Q + r" should be written as " + Q + r"\.", r"“\1” लाई “\2” लेख्नुपर्छ।"),
    (r"It may not be meant as an exact amount, so check it\.", "यो ठ्याक्कै रकम नहुन पनि सक्छ, त्यसैले जाँच्नुहोस्।"),
    # names
    (r"Sounds like " + Q + r" in your glossary but is spelled differently\.",
     r"तपाईंको शब्दसूचीको “\1” जस्तै सुनिन्छ, तर हिज्जे फरक छ।"),
    (r"It is also an ordinary word, so check which is meant\.", "यो साधारण शब्द पनि हो, त्यसैले कुन भन्न खोजिएको हो जाँच्नुहोस्।"),
    (r"Also spelled " + Q + r" at another point in this clip\.", r"यही क्लिपको अर्को ठाउँमा “\1” लेखिएको छ।"),
    # audio
    (r"The audio says " + Q + r" here, but no caption shows it\.", r"आवाजमा यहाँ “\1” भनिएको छ, तर कुनै क्याप्सनमा देखिँदैन।"),
    (Q + r" is in the caption but was not heard in the audio\.", r"“\1” क्याप्सनमा छ, तर आवाजमा सुनिएन।"),
    (r"The audio sounds like " + Q + r"\.", r"आवाजमा “\1” जस्तो सुनिन्छ।"),
    (r"The two sound alike, so check which is meant\.", "दुवै उस्तै सुनिन्छन्, त्यसैले कुन भन्न खोजिएको हो जाँच्नुहोस्।"),
    (r"A second listen clearly matches this, not the caption\.", "दोस्रो पटक सुन्दा पनि क्याप्सनसँग होइन, यसैसँग प्रस्ट मिल्यो।"),
    (r"(\S[^.“]*?(?:\([^)]*\))?) thought the caption was fine, but the word was heard very clearly\.",
     r"\1 ले क्याप्सन ठीक ठान्यो, तर यो शब्द धेरै प्रस्ट सुनियो।"),
    (r"The same caption was flagged at ([\d:;.]+), so check it here too\.", r"यही क्याप्सनमा \1 मा पनि समस्या देखियो, त्यसैले यहाँ पनि जाँच्नुहोस्।"),
    # notes beside a caption
    (r"OCR first read (.+?); most re-reads and the audio say (.+?)\.", r"सुरुमा \1 पढियो; धेरैजसो पुनः पढाइ र आवाजले \2 देखाउँछन्।"),
    (r"OCR read (.+?); the width of the caption shows it is (.+?)\.", r"\1 पढियो; क्याप्सनको चौडाइले यो \2 हो भन्ने देखाउँछ।"),
    # why an audio difference was not flagged
    (r"the speaker repeated a word", "बोल्दा शब्द दोहोरिएको"),
    (r"spelled as in the glossary", "शब्दसूचीमा जस्तै लेखिएको"),
    (r"the speech recogniser was unsure", "आवाज पहिचान पक्का भएन"),
    (r"they sound alike and the caption makes sense", "दुवै उस्तै सुनिन्छन् र क्याप्सनको अर्थ मिल्छ"),
    # names of the checks
    (r"Read captions \(OCR\)", "क्याप्सन पढ्ने (OCR)"),
    (r"Transcribe audio \(faster-whisper\)", "आवाजलाई पाठमा बदल्ने (faster-whisper)"),
    (r"Disclaimers and outros", "अस्वीकरण र अन्तिम दृश्य"),
    (r"(Disclaimer|Branded outro) not checked, (\S+) to (\S+)\.", lambda m: ui("{0} not checked, {1} to {2}.", ui(m[1]), m[2], m[3])),
    (r"none found", "केही भेटिएन"),
    (r"no captions were found outside the disclaimer or outro", "अस्वीकरण वा अन्तिम दृश्यबाहेक कुनै क्याप्सन भेटिएन"),
    (r"Spelling", "हिज्जे"),
    (r"Repeated words", "दोहोरिएका शब्द"),
    (r"Names against glossary\.txt", "शब्दसूचीसँग नाम दाँज्ने"),
    (r"Compare captions with audio", "क्याप्सनलाई आवाजसँग दाँज्ने"),
    (r"Listen again to the differences", "फरक ठाउँ फेरि सुन्ने"),
    (r"Judge audio differences", "आवाजका फरक छुट्याउने"),
    (r"Compare both wordings", "दुवै शब्दावली दाँज्ने"),
    (r"Misheard words and grammar", "गलत सुनिएका शब्द र व्याकरण"),
    (r"Numbers and money", "अङ्क र रकम"),
    (r"Full stops", "पूर्णविराम"),
    (r"Find questions", "प्रश्न खोज्ने"),
    (r"Question marks", "प्रश्नचिह्न"),
    # details of the checks
    (r"(\d+) captions; (\d+) of (\d+) samples needed OCR", r"\1 क्याप्सन; \3 मध्ये \2 नमुनामा OCR चाहियो"),
    (r"(\d+) words, (\S+) on graphics card", r"\1 शब्द, ग्राफिक्स कार्डमा \2"),
    (r"(\d+) words, (\S+) on processor", r"\1 शब्द, प्रोसेसरमा \2"),
    (r"(\d+) words checked", r"\1 शब्द जाँचियो"),
    (r"inside and across captions", "क्याप्सनभित्र र क्याप्सनहरूबीच"),
    (r"(\d+) glossary entries", r"शब्दसूचीमा \1 नाम"),
    (r"glossary\.txt is empty or missing", "शब्दसूची खाली छ वा भेटिएन"),
    (r"(\d+) differences found", r"\1 फरक भेटियो"),
    (r"(\d+) places", r"\1 ठाउँ"),
    (r"(\d+) where both sound alike", r"दुवै उस्तै सुनिने \1 ठाउँ"),
    (r"captions should have none", "क्याप्सनमा हुनु हुँदैन"),
    (r"after questions", "प्रश्नपछि"),
    (r"turned off in config\.toml", "सेटिङमा बन्द गरिएको छ"),
    (r"there was no transcript to compare with", "दाँज्नका लागि आवाजको पाठ थिएन"),
    (r'checker is set to "none" in config\.toml', "सेटिङमा भाषा जाँच बन्द गरिएको छ"),
    (r"needs the audio or a language checker", "आवाज वा भाषा जाँच चाहिन्छ"),
    # what went wrong
    (r"no captions were found in the caption areas set in config\.toml", "config.toml मा तोकिएको ठाउँमा कुनै क्याप्सन भेटिएन"),
    (r"no speech was recognised", "कुनै बोली पहिचान भएन"),
    (r"no sound could be read from this file", "यो फाइलबाट आवाज पढ्न सकिएन"),
    (r"could not read this file as a video", "यो फाइललाई भिडियोका रूपमा पढ्न सकिएन"),
    (r"FFmpeg stopped early: (.*)", r"FFmpeg बीचमै रोकियो: \1"),
    (r"Ollama gave an answer that could not be read, twice", "Ollama ले दुई पटक पढ्न नसकिने जवाफ दियो"),
    (r"Ollama said: (.*)", r"Ollama को सन्देश: \1"),
    (r"Ollama is not reachable at (\S+)\. Open the Ollama app and try again\. \((.*)\)",
     r"\1 मा Ollama भेटिएन। Ollama एप खोलेर फेरि प्रयास गर्नुहोस्। (\2)"),
    (r"Claude rejected the sign-in or API key", "Claude ले साइन-इन वा API key स्वीकार गरेन"),
    (r"Claude is rate limiting this account; try again later", "Claude ले यो खाताको प्रयोग अहिले सीमित गरेको छ; पछि फेरि प्रयास गर्नुहोस्"),
    (r"Claude API error (\d+): (.*)", r"Claude API मा त्रुटि \1: \2"),
    (r"could not reach the Claude API; check the internet connection", "Claude API मा पुग्न सकिएन; इन्टरनेट जडान जाँच्नुहोस्"),
    (r"Claude is not set up: (.*)", r"Claude सेटअप गरिएको छैन: \1"),
    (r"Claude stopped without a usable answer \((.*?)\)", r"Claude काम लाग्ने जवाफ नदिई रोकियो (\1)"),
    (r'unknown checker "(.*?)" in config\.toml \(use ollama, claude or none\)',
     r'config.toml मा "\1" भन्ने भाषा जाँच चिनिएन (ollama, claude वा none प्रयोग गर्नुहोस्)'),
    (r"the language checker kept changing the wording, so its question marks can't be placed",
     "भाषा जाँचले शब्द बदलिरह्यो, त्यसैले प्रश्नचिह्नको ठाउँ तोक्न सकिएन"),
    (r"the file is no longer there", "फाइल अब त्यहाँ छैन"),
    (r"This clip could not be checked: (.*)", lambda m: "यो क्लिप जाँच्न सकिएन: " + say(m[1])),
    # progress
    (r"starting", "सुरु हुँदै"),
    (r"reading captions", "क्याप्सन पढ्दै"),
    (r"listening to the audio", "आवाज सुन्दै"),
    (r"asking (.+) about (\d+) audio differences", r"आवाजका \2 फरकबारे \1 लाई सोध्दै"),
    (r"asking (.+) to read the captions", r"\1 लाई क्याप्सन पढाउँदै"),
    # answers from the page's server
    (r"That clip is no longer in the list\.", "त्यो क्लिप अब सूचीमा छैन।"),
    (r"There are no videos in (.+)\.", r"\1 मा भिडियो छैन।"),
    (NO_VIDEO, r"\1 यो एपले खोल्न सक्ने भिडियो होइन।"),
    (r"This clip is waiting or being checked\. Press Stop first\.", "यो क्लिप पालोमा छ वा जाँचिँदै छ। पहिले “रोक्नुहोस्” थिच्नुहोस्।"),
    (r"Clips are still being checked\. Press Stop first\.", "क्लिप अझै जाँचिँदै छन्। पहिले “रोक्नुहोस्” थिच्नुहोस्।"),
    (r"Unknown answer\.", "जवाफ चिनिएन।"),
    (r"Unknown setting\.", "सेटिङ चिनिएन।"),
    (r"Use letters, numbers, spaces and dashes for the glossary name, up to 40 characters\.",
     "शब्दसूचीको नाममा अक्षर, अङ्क, खाली ठाउँ र ड्यास मात्र प्रयोग गर्नुहोस्, बढीमा 40 अक्षर।"),
    (r"There is already a glossary called (.+)\.", r"\1 नामको शब्दसूची पहिल्यै छ।"),
    (r"Type the name first\.", "पहिले नाम लेख्नुहोस्।"),
    (r"The file window is already open\. It may be behind this one\.", "फाइल छान्ने विन्डो पहिल्यै खुला छ। यो विन्डोको पछाडि हुन सक्छ।"),
    (r"The file window could not open\. Drag the clips onto the page instead\.", "फाइल छान्ने विन्डो खुलेन। बरु क्लिप तानेर यो पृष्ठमा छोड्नुहोस्।"),
    (r"The report file is no longer there\. Check the clip again to make a new one\.", "रिपोर्ट फाइल अब त्यहाँ छैन। नयाँ बनाउन क्लिप फेरि जाँच्नुहोस्।"),
    (r"That is too large\.", "यो धेरै ठूलो भयो।"),
    (r"There is not enough free disk space for a copy\. Use Add clips instead\.", "कपी राख्न डिस्कमा पर्याप्त खाली ठाउँ छैन। बरु “क्लिप थप्नुहोस्” प्रयोग गर्नुहोस्।"),
    (r"Something went wrong: (.*)", r"केही गडबड भयो: \1"),
    (r"Ollama doesn't have the model yet\. Run this once: (.+)", r"Ollama मा मोडेल अझै छैन। यो एक पटक चलाउनुहोस्: \1"),
    (r"The app was updated\. Close the black Clips Caption Checker window and start it again, or checks still use the older version\.",
     "एप अपडेट भएको छ। कालो Clips Caption Checker विन्डो बन्द गरेर फेरि सुरु गर्नुहोस्, नत्र जाँच पुरानै संस्करणले गर्छ।"),
    (r"Ollama isn't running\. Open the Ollama app, or the language checks won't run\.", "Ollama चलिरहेको छैन। Ollama एप खोल्नुहोस्, नत्र भाषा जाँच चल्दैन।"),
    (r"Claude is chosen: caption and transcript text is sent to Anthropic and billed to your account\.",
     "Claude छानिएको छ: क्याप्सन र आवाजको पाठ Anthropic लाई पठाइन्छ र शुल्क तपाईंको खातामा लाग्छ।"),
    (r"Times are seconds:frames\.", "समय सेकेन्ड:फ्रेममा छ।"),
]]


def ui(text, *a):
    """A fixed text, with {0}, {1} filled in."""
    return UI.get(text, text).format(*a)


def _read(text):
    """Translates sentence by sentence. Returns the Nepali and whatever was not recognised."""
    out, rest = [], text.strip()
    while rest:
        for p, t in MESSAGES:
            m = p.match(rest)
            if m:
                out.append(t(m) if callable(t) else m.expand(t))
                rest = rest[m.end():].strip()
                break
        else:
            break
    return out, rest


def say(text):
    """A message from the app. Anything not recognised stays in English, so nothing is hidden."""
    out, rest = _read(text)
    return " ".join(out + [rest] * bool(rest))


def why(text, kind):
    """One line of explanation under a flag."""
    out, rest = _read(text)
    if rest and (out or "wording" in kind):       # only the language model's own words are left over
        return " ".join(out + [LOOK if out else WRONG])
    return say(text)


def not_flagged(reason):
    out, rest = _read(reason)
    return FINE if rest or not out else " ".join(out)


def kinds(kind):
    return " + ".join(ui(k) for k in kind.split(" + "))
