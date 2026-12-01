"""Build the 5 Kerala to Germany Shorts with a Malayalam voiceover (Piper, ml_IN voice).
Each scene's length follows its spoken line, so voice, captions and visuals stay in sync.
Usage: python3 build_shorts.py [voice=arjun|meera] [only=1,2,...]"""
import json, subprocess, sys, wave, os
from piper import PiperVoice, SynthesisConfig

SP = os.path.dirname(os.path.abspath(__file__))
OUTDIR = "/home/user/jj/03-videos"
args = dict(a.split("=") for a in sys.argv[1:])
VOICE = args.get("voice", "arjun"); ONLY = set(args.get("only", "1,2,3,4,5").split(","))
voice = PiperVoice.load(f"{SP}/voices/ml_IN-{VOICE}-medium.onnx")
CFG = SynthesisConfig(length_scale=0.9, noise_scale=0.6, noise_w_scale=0.7)
YEL, MUT = [255, 206, 0], [170, 182, 210]
LEAD, GAP, TAIL = 0.3, 0.35, 1.2  # seconds of silence before, between scenes, after

SHORTS = {
 "1": {"name": "short-01-salary-while-studying", "scenes": [
   ({"type": "lines", "shake": True, "y": 520, "lines": [{"t": "PADIKKAN PAISA VENDA", "size": 92}, {"t": "SALARY KITTUM!", "c": YEL, "size": 130}]},
    "ജർമ്മനിയിൽ പഠിക്കുമ്പോൾ തന്നെ മാസം സാലറി കിട്ടും എന്ന് അറിയാമോ?", "Germany-yil padikkumbol thanne maasam salary kittum ennu ariyamo?"),
   ({"type": "lines", "y": 520, "lines": [{"t": "AUSBILDUNG", "c": YEL, "size": 130}, {"t": "Job training · 2–3 varsham", "size": 70}]},
    "ഇതിന്റെ പേര് ഔസ്ബിൽഡുങ്. ഒരു ജോബ് ട്രെയിനിങ് ആണ്. രണ്ടോ മൂന്നോ വർഷം.", "Ithinte peru Ausbildung. Oru job training aanu, 2-3 varsham."),
   ({"type": "lines", "y": 520, "lines": [{"t": "CLASS + JOLI", "size": 120}, {"t": "= MAASAM STIPEND", "c": YEL, "size": 96}]},
    "ക്ലാസും ജോലിയും ഒരുമിച്ച്. കമ്പനി നിങ്ങൾക്ക് മാസം സ്റ്റൈപ്പൻഡ് തരും.", "Class-um joliyum orumichu. Company ningalkku maasam stipend tharum."),
   ({"type": "list", "line1": "ORUPAADU OPTIONS", "line1_y": 330, "y": 560, "items": ["NURSING", "HOTEL", "MECHANIC", "IT"], "footer": "German B1/B2 venam"},
    "നഴ്സിങ്, ഹോട്ടൽ, മെക്കാനിക്, ഐടി. ഒരുപാട് ഓപ്ഷൻസ്. ജർമ്മൻ ബി വൺ അല്ലെങ്കിൽ ബി ടു വേണം.", "Nursing, hotel, mechanic, IT. Orupaadu options. German B1/B2 venam."),
   ({"type": "end", "y": 330, "lines": [{"t": "FOLLOW CHEYYU", "c": YEL, "size": 110}, {"t": "Full details channel-il undu", "size": 62}]},
    "ഫുൾ ഡീറ്റെയിൽസ് എന്റെ ചാനലിൽ ഉണ്ട്. ഫോളോ ചെയ്യൂ. കേരള ടു ജർമ്മനി!", "Full details ente channel-il undu. Follow cheyyu, Kerala to Germany!")]},
 "2": {"name": "short-02-agent-scam", "scenes": [
   ({"type": "stop", "line1": "AGENT-NU PAISA KODUKKALLE!", "line1_y": 960, "line1_size": 84},
    "ജർമ്മനിയിലെ ജോലിക്ക് ഏജന്റിന് അഞ്ച് ലക്ഷം കൊടുക്കാൻ പോകുന്നോ? സ്റ്റോപ്പ്!", "Germany job-nu agent-nu 5 lakh kodukkan pokunno? STOP!"),
   ({"type": "flags", "items": ["\"GUARANTEED JOB\"", "\"GUARANTEED VISA\""]},
    "ഗ്യാരണ്ടീഡ് ജോബ്, ഗ്യാരണ്ടീഡ് വിസ. ഈ വാക്ക് കേട്ടാൽ സൂക്ഷിക്കുക.", "'Guaranteed job, guaranteed visa' — ee vaakku kettal sookshikkuka."),
   ({"type": "site", "line1": "OFFICIAL WEBSITE", "line1_y": 380, "site": "make-it-in-germany.com", "chips": ["FREE", "OFFICIAL", "SAFE"]},
    "ജർമ്മനിയുടെ ഒഫീഷ്യൽ വെബ്സൈറ്റ് ഉണ്ട്. മേക്ക് ഇറ്റ് ഇൻ ജർമ്മനി ഡോട്ട് കോം. എല്ലാം ഫ്രീയായി അവിടെ ഉണ്ട്.", "Germany-ude official website undu: make-it-in-germany.com. Ellam free-aayi avide undu."),
   ({"type": "lines", "y": 430, "tick": True, "lines": [{"t": "NURSES-NU", "c": YEL, "size": 110}, {"t": "GOVERNMENT PROGRAMME UNDU", "size": 84}, {"t": "Ningal thanne apply cheyyam", "c": MUT, "size": 60}]},
    "നഴ്സുമാർക്ക് ഗവൺമെന്റ് പ്രോഗ്രാമും ഉണ്ട്. നിങ്ങൾക്ക് തന്നെ അപ്ലൈ ചെയ്യാം.", "Nurses-nu government programme-um undu. Ningal thanne apply cheyyam."),
   ({"type": "end", "y": 330, "lines": [{"t": "SHARE CHEYYU", "c": YEL, "size": 120}, {"t": "Oru Malayaliyude lakhs rakshikkaam", "size": 62}]},
    "ഈ വീഡിയോ ഷെയർ ചെയ്യൂ. ഒരു മലയാളിയുടെ ലക്ഷങ്ങൾ രക്ഷിക്കാം.", "Ee video share cheyyu — oru Malayaliyude lakhs rakshikkaam.")]},
 "3": {"name": "short-03-kerala-vs-germany", "scenes": [
   ({"type": "lines", "shake": True, "y": 500, "lines": [{"t": "KERALA vs GERMANY", "size": 96}, {"t": "3 SHOCKS!", "c": YEL, "size": 150}]},
    "ജർമ്മനിയിൽ ആദ്യം വരുമ്പോൾ മലയാളികൾ ഞെട്ടുന്ന മൂന്ന് കാര്യങ്ങൾ!", "Germany-yil aadyam varumbol Malayalikal njettunna 3 karyangal!"),
   ({"type": "lines", "y": 480, "stagger": 0.6, "lines": [{"t": "#1", "c": MUT, "size": 80}, {"t": "SUNDAY", "c": YEL, "size": 150}, {"t": "Kadakal adachirikkum", "size": 76}]},
    "ഒന്ന്: ഞായറാഴ്ച മിക്ക കടകളും അടച്ചിരിക്കും. ഷോപ്പിങ് ശനിയാഴ്ച തീർക്കണം!", "Onnu: Sunday mikka kadakalum adachirikkum. Shopping Saturday-il theerkkanam!"),
   ({"type": "lines", "y": 480, "stagger": 0.6, "lines": [{"t": "#2", "c": MUT, "size": 80}, {"t": "PIPE VELLAM", "c": YEL, "size": 130}, {"t": "Neritte kudikkam!", "size": 76}]},
    "രണ്ട്: പൈപ്പ് വെള്ളം നേരിട്ട് കുടിക്കാം. ഫിൽറ്റർ വേണ്ട.", "Randu: Pipe vellam neritte kudikkam. Filter venda."),
   ({"type": "lines", "y": 480, "stagger": 0.6, "lines": [{"t": "#3", "c": MUT, "size": 80}, {"t": "PFAND", "c": YEL, "size": 150}, {"t": "Kuppi thirichu koduthal paisa!", "size": 70}]},
    "മൂന്ന്: കുപ്പി തിരിച്ചു കൊടുത്താൽ പൈസ തിരിച്ചു കിട്ടും. ഇതിന് ഫാൻഡ് എന്ന് പറയും.", "Moonnu: Kuppi thirichu koduthal paisa thirichu kittum. Ithinu 'Pfand' ennu parayum."),
   ({"type": "end", "y": 330, "lines": [{"t": "COMMENT CHEYYU", "c": YEL, "size": 110}, {"t": "Ethaanu ningalkku ishtam?", "size": 64}]},
    "നിങ്ങൾക്ക് ഏതാണ് ഏറ്റവും ഇഷ്ടം? കമന്റ് ചെയ്യൂ!", "Ningalkku eathu aanu ettavum ishtam? Comment cheyyu!")]},
 "4": {"name": "short-04-german-words", "scenes": [
   ({"type": "lines", "shake": True, "y": 500, "lines": [{"t": "5 WORDS =", "size": 110}, {"t": "GERMANY SURVIVAL", "c": YEL, "size": 104}]},
    "ജർമ്മനിയിൽ ഈ അഞ്ച് വാക്കുകൾ മാത്രം മതി, സർവൈവ് ചെയ്യാൻ!", "Germany-yil ee 5 words mathram mathi, survive cheyyan!")] + [
   ({"type": "lines", "y": 470, "stagger": 0.35, "lines": [{"t": f"#{i}", "c": MUT, "size": 80}, {"t": de, "c": YEL, "size": sz}, {"t": "= " + en, "size": 86}]}, ml, f"{de.capitalize()} = {en}")
   for i, (de, en, sz, ml) in enumerate([
     ("HALLO", "Hello", 170, "ഒന്ന്. ഹാലോ. അതായത്, ഹലോ."),
     ("DANKE", "Thank you", 170, "രണ്ട്. ഡാങ്കെ. അതായത്, താങ്ക് യൂ."),
     ("BITTE", "Please", 170, "മൂന്ന്. ബിറ്റെ. അതായത്, പ്ലീസ്."),
     ("ENTSCHULDIGUNG", "Sorry", 96, "നാല്. എന്റ്ഷുൾഡിഗുങ്. അതായത്, സോറി."),
     ("TSCHÜSS", "Bye!", 170, "അഞ്ച്. ച്യൂസ്. അതായത്, ബൈ!")], 1)] + [
   ({"type": "end", "y": 330, "lines": [{"t": "DAILY 1 WORD", "c": YEL, "size": 116}, {"t": "Learn German in Malayalam", "size": 62}]},
    "ദിവസവും ഒരു ജർമ്മൻ വാക്ക് പഠിക്കാൻ ഫോളോ ചെയ്യൂ! ച്യൂസ്!", "Daily oru German word-nu follow cheyyu! Tschüss!")]},
 "5": {"name": "short-05-opportunity-card", "scenes": [
   ({"type": "lines", "shake": True, "y": 520, "lines": [{"t": "JOB OFFER ILLATHE", "size": 100}, {"t": "GERMANY?", "c": YEL, "size": 160}]},
    "ജോബ് ഓഫർ ഇല്ലാതെ ജർമ്മനിയിൽ പോകാൻ പറ്റുമോ? പറ്റും!", "Job offer illathe Germany-yil povan pattumo? Pattum!"),
   ({"type": "lines", "y": 500, "lines": [{"t": "OPPORTUNITY CARD", "c": YEL, "size": 110}, {"t": "Chancenkarte", "size": 84}]},
    "ഇതിന്റെ പേര് ഓപ്പർച്യൂണിറ്റി കാർഡ്. ജർമ്മൻ ഭാഷയിൽ, ഷാൻസൻകാർട്ടെ.", "Ithinte peru Opportunity Card, Chancenkarte."),
   ({"type": "list", "line1": "POINTS SYSTEM", "line1_y": 330, "y": 560, "items": ["PADIPPU", "EXPERIENCE", "LANGUAGE", "AGE"]},
    "പോയിന്റ്സ് സിസ്റ്റം ആണ്. പഠിപ്പ്, എക്സ്പീരിയൻസ്, ലാംഗ്വേജ്, പ്രായം. എല്ലാം നോക്കും.", "Points system aanu: padippu, experience, language, age. Ellam nokkum."),
   ({"type": "lines", "y": 470, "tick": True, "lines": [{"t": "GERMANY-YIL POYI", "size": 96}, {"t": "JOLI THEDAM", "c": YEL, "size": 120}, {"t": "+ part-time joli cheyyam", "c": MUT, "size": 62}]},
    "ജർമ്മനിയിൽ പോയി ജോലി തേടാം. തേടുമ്പോൾ പാർട്ട് ടൈം ജോലിയും ചെയ്യാം.", "Germany-yil poyi joli thedam. Thedumbol part-time joli-um cheyyam."),
   ({"type": "end", "y": 330, "lines": [{"t": "FULL PROCESS", "c": YEL, "size": 116}, {"t": "Next video-il! Miss aakaruthu", "size": 62}]},
    "ഫുൾ പ്രോസസ്സ് അടുത്ത വീഡിയോയിൽ! ഫോളോ ചെയ്യൂ, മിസ്സ് ആകരുത്!", "Full process next video-il! Follow cheyyu, miss aakaruthu!")]},
 "6": {"name": "short-06-goethe-vs-telc", "scenes": [
   ({"type": "lines", "shake": True, "y": 520, "lines": [{"t": "GOETHE vs TELC", "c": YEL, "size": 120}, {"t": "Eathu exam ezhuthanam?", "size": 76}]},
    "ജർമ്മൻ ലാംഗ്വേജ് എക്സാം: ഗൊയ്ഥെ ആണോ ടെൽക് ആണോ എഴുതേണ്ടത്?", "German language exam: Goethe aano telc aano ezhuthendathu?"),
   ({"type": "lines", "y": 500, "lines": [{"t": "RANDUM OK!", "c": YEL, "size": 130}, {"t": "Germany randum accept cheyyum", "size": 66}]},
    "രണ്ടും ജർമ്മനി അംഗീകരിക്കുന്ന സർട്ടിഫിക്കറ്റുകൾ ആണ്.", "Randum Germany angeekarikkunna certificates aanu."),
   ({"type": "list", "line1": "SELECT CHEYYAN NOKKU", "line1_y": 330, "y": 560, "items": ["EXAM DATE", "CENTRE DOORAM", "FEES"]},
    "എക്സാം ഡേറ്റ്, സെന്റർ എത്ര ദൂരം, ഫീസ്. ഇത് മൂന്നും നോക്കി സെലക്ട് ചെയ്യൂ.", "Exam date, centre ethra dooram, fees. Ithu moonnum nokki select cheyyu."),
   ({"type": "lines", "y": 480, "tick": True, "lines": [{"t": "TIP", "c": MUT, "size": 70}, {"t": "Employer / university", "size": 76}, {"t": "chodikkunnathu nokku", "c": YEL, "size": 80}]},
    "പക്ഷേ, നിങ്ങളുടെ എംപ്ലോയർ അല്ലെങ്കിൽ യൂണിവേഴ്സിറ്റി ഏത് ചോദിക്കുന്നു എന്ന് ആദ്യം ചെക്ക് ചെയ്യൂ.", "Pakshe ningalude employer allenkil university eathu chodikkunnu ennu aadyam check cheyyu."),
   ({"type": "end", "y": 330, "lines": [{"t": "SAVE CHEYYU", "c": YEL, "size": 116}, {"t": "Exam-nu munpu upakarikkum", "size": 62}]},
    "ഈ വീഡിയോ സേവ് ചെയ്യൂ. ഫോളോ ചെയ്യൂ!", "Ee video save cheyyu. Follow cheyyu!")]},
 "7": {"name": "short-07-german-numbers", "scenes": [
   ({"type": "lines", "shake": True, "y": 500, "lines": [{"t": "GERMAN NUMBERS", "size": 104}, {"t": "1 TO 5", "c": YEL, "size": 150}]},
    "ജർമ്മൻ ഭാഷയിൽ ഒന്ന് മുതൽ അഞ്ച് വരെ എണ്ണാൻ പഠിക്കാം!", "German-il onnu muthal anchu vare ennan padikkam!")] + [
   ({"type": "lines", "y": 470, "stagger": 0.35, "lines": [{"t": n, "c": MUT, "size": 90}, {"t": de, "c": YEL, "size": 170}, {"t": "= " + ml_word, "size": 86}]}, sp, f"{n} = {de.capitalize()}")
   for n, de, ml_word, sp in [
     ("1", "EINS", "Onnu", "ഒന്ന്. ഐൻസ്."), ("2", "ZWEI", "Randu", "രണ്ട്. ത്സ്വൈ."), ("3", "DREI", "Moonnu", "മൂന്ന്. ഡ്രൈ."),
     ("4", "VIER", "Naalu", "നാല്. ഫിയർ."), ("5", "FÜNF", "Anchu", "അഞ്ച്. ഫ്യൂൻഫ്.")]] + [
   ({"type": "end", "y": 330, "lines": [{"t": "DAILY GERMAN", "c": YEL, "size": 116}, {"t": "Follow for Day 3", "size": 62}]},
    "നാളെ അടുത്ത ലെസ്സൺ! ഫോളോ ചെയ്യൂ. ച്യൂസ്!", "Naale adutha lesson! Follow cheyyu. Tschüss!")]},
 "8": {"name": "short-08-documents", "scenes": [
   ({"type": "lines", "shake": True, "y": 500, "lines": [{"t": "GERMANY POKUNNATHINU MUNPU", "size": 80}, {"t": "3 DOCUMENTS", "c": YEL, "size": 130}]},
    "ജർമ്മനിയിൽ പോകാൻ പ്ലാൻ ഉണ്ടോ? ഇപ്പോൾ തന്നെ ഈ മൂന്ന് ഡോക്യുമെന്റ്സ് റെഡി ആക്കൂ!", "Germany-yil povan plan undo? Ippol thanne ee 3 documents ready aakku!"),
   ({"type": "list", "line1": "READY AAKKU", "line1_y": 330, "y": 560, "items": ["PASSPORT", "CERTIFICATES", "LANGUAGE CERT"]},
    "ഒന്ന്, പാസ്പോർട്ട്. രണ്ട്, പഠിപ്പിന്റെ സർട്ടിഫിക്കറ്റുകൾ. മൂന്ന്, ജർമ്മൻ അല്ലെങ്കിൽ ഇംഗ്ലീഷ് ലാംഗ്വേജ് സർട്ടിഫിക്കറ്റ്.", "Onnu passport. Randu padippinte certificates. Moonnu German allenkil English language certificate."),
   ({"type": "lines", "y": 480, "tick": True, "lines": [{"t": "PASSPORT", "c": YEL, "size": 120}, {"t": "Validity check cheyyu!", "size": 76}]},
    "പാസ്പോർട്ടിന്റെ എക്സ്പയറി ഡേറ്റ് ഇപ്പോൾ തന്നെ ചെക്ക് ചെയ്യൂ.", "Passport-inte expiry date ippol thanne check cheyyu."),
   ({"type": "end", "y": 330, "lines": [{"t": "SHARE CHEYYU", "c": YEL, "size": 116}, {"t": "Germany plan ulla friend-nu", "size": 62}]},
    "ജർമ്മനി പ്ലാൻ ഉള്ള ഫ്രണ്ടിന് ഷെയർ ചെയ്യൂ!", "Germany plan ulla friend-nu share cheyyu!")]},
 "9": {"name": "short-09-weather", "scenes": [
   ({"type": "lines", "shake": True, "y": 520, "lines": [{"t": "KERALA CHOODU", "size": 100}, {"t": "vs GERMANY THANUPPU", "c": YEL, "size": 92}]},
    "കേരളത്തിലെ ചൂടിൽ നിന്ന് ജർമ്മനിയിലെ തണുപ്പിലേക്ക്. റെഡി ആണോ?", "Keralathile choodil ninnu Germany-ile thanuppilekku. Ready aano?"),
   ({"type": "lines", "y": 480, "stagger": 0.6, "lines": [{"t": "WINTER", "c": YEL, "size": 150}, {"t": "Snow peyyum, nalla thanuppu", "size": 70}]},
    "ശൈത്യകാലത്ത് നല്ല തണുപ്പാണ്. ചിലയിടത്ത് മഞ്ഞ് പെയ്യും.", "Winter-il nalla thanuppu aanu. Chilayidathu snow peyyum."),
   ({"type": "lines", "y": 480, "stagger": 0.6, "lines": [{"t": "4:30 PM", "c": YEL, "size": 150}, {"t": "Winter-il nerathe iruttum", "size": 70}]},
    "വിന്ററിൽ വൈകുന്നേരം നേരത്തെ ഇരുട്ടും.", "Winter-il vaikunneram nerathe iruttum."),
   ({"type": "list", "line1": "KONDU POKANAM", "line1_y": 330, "y": 560, "items": ["NALLA JACKET", "THERMALS", "GLOVES"]},
    "നല്ല ജാക്കറ്റ്, തെർമൽസ്, ഗ്ലൗസ്. ഇത് നിർബന്ധം!", "Nalla jacket, thermals, gloves. Ithu nirbandham!"),
   ({"type": "end", "y": 330, "lines": [{"t": "COMMENT CHEYYU", "c": YEL, "size": 110}, {"t": "Thanuppu ishtamano?", "size": 64}]},
    "നിങ്ങൾക്ക് തണുപ്പ് ഇഷ്ടമാണോ? കമന്റ് ചെയ്യൂ!", "Ningalkku thanuppu ishtamaano? Comment cheyyu!")]},
 "10": {"name": "short-10-study-free", "scenes": [
   ({"type": "lines", "shake": True, "y": 500, "lines": [{"t": "GERMANY-YIL", "size": 110}, {"t": "FREE PADIPPU?", "c": YEL, "size": 130}]},
    "ജർമ്മനിയിൽ ഫ്രീ ആയി പഠിക്കാം എന്ന് കേട്ടിട്ടുണ്ടോ? സത്യം ആണ്, പക്ഷേ!", "Germany-yil free aayi padikkam ennu kettittundo? Sathyam aanu, pakshe!"),
   ({"type": "lines", "y": 480, "tick": True, "lines": [{"t": "PUBLIC UNIVERSITY", "c": YEL, "size": 100}, {"t": "Mikkathilum tuition fees illa", "size": 66}]},
    "മിക്ക പബ്ലിക് യൂണിവേഴ്സിറ്റികളിലും ട്യൂഷൻ ഫീസ് ഇല്ല.", "Mikka public university-kalilum tuition fees illa."),
   ({"type": "list", "line1": "PAKSHE VENAM", "line1_y": 330, "y": 560, "items": ["SEMESTER FEE", "LIVING COST", "BLOCKED ACCOUNT"]},
    "പക്ഷേ ചെറിയ സെമസ്റ്റർ ഫീസ്, ജീവിക്കാനുള്ള ചിലവ്, ബ്ലോക്ക്ഡ് അക്കൗണ്ട്. ഇതൊക്കെ വേണം.", "Pakshe cheriya semester fee, living cost, blocked account. Ithokke venam."),
   ({"type": "end", "y": 330, "lines": [{"t": "FULL VIDEO SOON", "c": YEL, "size": 104}, {"t": "Follow cheyyu", "size": 66}]},
    "ഫുൾ ഡീറ്റെയിൽസ് അടുത്ത വീഡിയോയിൽ. ഫോളോ ചെയ്യൂ!", "Full details adutha video-il. Follow cheyyu!")]}
}

def synth(text, path):
    with wave.open(path, "wb") as w: voice.synthesize_wav(text, w, syn_config=CFG)
    with wave.open(path) as w: return w.getnframes() / w.getframerate(), w.getframerate()

for key in sorted(ONLY, key=int):
    sh = SHORTS[key]; work = f"{SP}/build/{sh['name']}"; os.makedirs(work, exist_ok=True)
    t = LEAD; scenes, caps, parts = [], [], []
    for i, (scene, ml, cap) in enumerate(sh["scenes"]):
        wavp = f"{work}/s{i}.wav"; d, sr = synth(ml, wavp)
        start = t - (LEAD if i == 0 else 0)
        end = t + d + (GAP if i < len(sh["scenes"]) - 1 else TAIL)
        scenes.append(dict(scene, start=round(start, 3), end=round(end, 3)))
        caps.append({"start": round(t, 3), "end": round(t + d, 3), "text": cap})
        parts.append((t, wavp)); t = end
    dur = round(t, 3)
    # place each line at its start time on one silent track
    inputs, filt = [], []
    for j, (st, wp) in enumerate(parts):
        inputs += ["-i", wp]; filt.append(f"[{j}:a]adelay={int(st*1000)}|{int(st*1000)}[d{j}]")
    filt.append("".join(f"[d{j}]" for j in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0,apad,atrim=0:{dur}[v]")
    vo = f"{work}/voice.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt), "-map", "[v]", vo], check=True)
    spec = {"duration": dur, "logo": "/home/user/jj/00-brand/profile-picture.png", "voice": vo, "scenes": scenes, "captions": caps,
            "presenter": "/home/user/jj/00-brand/meera-ai-host.png", "stills": [int((s["start"] + min(2.5, (s["end"] - s["start"]) * 0.7)) * 30) for s in scenes]}
    sp = f"{work}/spec.json"; json.dump(spec, open(sp, "w"), ensure_ascii=False, indent=1)
    out = f"{OUTDIR}/{sh['name']}.mp4"
    subprocess.run(["python3", f"{SP}/make_short.py", sp, out], check=True)
    print(f"Short {key}: {out}  ({dur:.1f}s)")
