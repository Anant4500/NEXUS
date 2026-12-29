"""Find people and places named in running text: FIRs, statements, reports.

A pair of capitalised words is not enough to call something a person: "Police
Station" and "Deccan Gymkhana" are capitalised too. A name counts when there
is a reason to believe it, and the reason is kept with the item:

* it is a common Indian first name or surname, or
* the words around it say so: "accused ...", "Mr ...", "... s/o ...",
  "... aged 34", "... stated".

Text in Hindi, Marathi and Urdu has no capitals, so there the lists and the
cue words decide. Everything found here is a proposal for the investigator.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple

from .language.transliterate import normalize_for_match

FIRST_NAMES = """
Aakash Aarav Aarti Abdul Abhay Abhijeet Abhijit Abhinav Abhishek Aditi Aditya Afzal Ahmad Ahmed Ajay Ajit Akash
Akbar Akhil Akhilesh Akram Akshay Alka Ali Alok Aman Amar Amarjeet Ameer Amina Amir Amit Amita Amol Amrit Amruta
Anand Ananya Anant Anil Anita Anjali Anju Ankit Ankita Ankush Anmol Anthony Anuj Anup Anupam Anuradha Anwar Aparna
Archana Arif Arjun Arman Arun Aruna Arvind Asad Asha Ashish Ashok Ashutosh Ashwin Ashwini Asif Aslam Atul Avinash
Ayesha Ayush Azhar Aziz Babita Babu Balaji Baldev Balwant Bharat Bharati Bhaskar Bhavna Bhushan Bilal Bina Bipin
Brijesh Chandan Chandra Chandrakant Chandrashekhar Charan Chetan Chirag Daniel Danish Darshan Datta Dattatray David
Dayanand Deepa Deepak Deepali Deepika Dev Devendra Devidas Dhananjay Dharmendra Dhiraj Dilip Dinesh Divya Dnyaneshwar
Durga Eknath Eshwar Faisal Farhan Farida Farooq Fatima Feroz Firoz Francis Gajanan Ganesh Gaurav Gauri Gautam Geeta
George Girish Gopal Govind Gulab Gulshan Gurpreet Hamid Hanumant Harbhajan Hari Harish Harjeet Harpreet Harsh Harshad
Hasan Haseena Heena Hemant Hina Hitesh Hussain Ibrahim Imran Indira Iqbal Irfan Ishaan Ishwar Ismail Jagdish Jai James
Jamil Janardan Jaspal Jatin Javed Jaya Jayant Jayesh Jaywant Jitendra John Joseph Jyoti Kabir Kailash Kalpana Kamal
Kamlesh Kanchan Kapil Karan Kartik Karthik Kashinath Kaushal Kavita Kavya Ketan Khalid Kiran Kirti Kishan Kishor Kishore
Komal Krishna Kuldeep Kunal Kusum Lakshman Lakshmi Lalit Lalita Lata Latif Laxman Laxmi Leela Lokesh Madan Madhav
Madhavi Madhu Madhuri Mahadev Mahendra Mahesh Mahmood Mala Mamta Mandar Manish Manisha Manjeet Manju Manjula Manoj
Mansoor Mary Maruti Maya Meena Meera Megha Mehmood Michael Milind Mina Minakshi Mithun Mohammad Mohammed Mohan Mohit
Mohsin Mona Mubarak Mukesh Mukund Mumtaz Munna Murali Mustafa Nadeem Nagesh Naina Nana Nandini Nandkishor Narayan
Narendra Naresh Nasir Naveen Navin Navnath Nazir Neelam Neeraj Neeta Neha Nikhil Nikita Nilesh Nilima Nirmala Nisha
Nitesh Nitin Noor Omkar Omprakash Pallavi Pandurang Pankaj Paresh Parvati Parveen Pavan Pawan Payal Peter Pooja Poonam
Prabhakar Prabhu Pradeep Pradip Pradnya Prafulla Prakash Pramod Pranav Pranay Prasad Prasanna Prashant Pratap Pratibha
Pratik Praveen Pravin Preeti Prem Priti Priya Priyanka Puja Pushpa Radha Raghav Raghunath Rahim Rahul Raj Raja Rajan
Rajani Rajaram Rajat Rajeev Rajendra Rajesh Rajeshwari Rajiv Rajkumar Rajni Raju Rakesh Ram Rama Raman Ramchandra
Ramdas Ramesh Rameshwar Ramlal Rani Ranjana Ranjeet Ranjit Rashid Rashmi Ravi Ravindra Rehana Rekha Renu Renuka
Reshma Ricky Riya Riyaz Rohan Rohini Rohit Rubina Rukhsana Rupa Rupali Rupesh Sachin Sadashiv Sagar Sahil Saif Sajid
Salim Salma Salman Sameer Samir Samuel Sandeep Sandhya Sandip Sangeeta Sangita Sanjay Sanjeev Sanjiv Sanket Santosh
Sapna Sara Sarika Sarita Satish Satyam Savita Seema Shabana Shabbir Shabnam Shahid Shahnaz Shahrukh Shailesh Shakeel
Shakil Shalini Shankar Shantanu Sharad Sharda Sharmila Shashi Shashikant Sheela Sheetal Shekhar Shilpa Shiv Shivaji
Shivam Shobha Shraddha Shreya Shrikant Shubham Shweta Shyam Siddharth Sikandar Sima Smita Sneha Sohail Somnath Sonal
Sonali Sonia Sonu Srinivas Subhash Sudarshan Sudhakar Sudhir Sujata Sukhdev Sultan Suman Sumit Sunanda Sundar Sunil
Sunita Suraj Surekha Surendra Suresh Surjeet Sushil Sushma Swapnil Swati Tabrez Tanaji Tanmay Tanvi Tarun Taufiq
Tukaram Tushar Uday Ujjwal Uma Umar Umesh Urmila Usha Usman Uttam Vaibhav Vandana Varsha Varun Vasant Vasudev Vedant
Veena Venkat Venkatesh Vicky Vidya Vijay Vijaya Vikas Vikram Vikrant Vilas Vimal Vinay Vinayak Vineet Vinod Vipin
Vipul Virendra Vishal Vishnu Vishwanath Vishwas Vithal Vitthal Vivek Waseem Wasim Yadav Yakub Yamini Yash Yashwant
Yasin Yasmin Yogesh Yogita Yunus Yusuf Zaheer Zahid Zaid Zakir Zarina Zeenat Zubair
""".split()

SURNAMES = """
Acharya Agarwal Aggarwal Agrawal Ahirwar Ahmad Ahmed Ahuja Alam Ali Ansari Apte Arora Awasthi Babar Bagul Baig Bajaj
Bakshi Banerjee Bansal Barve Basu Bedekar Bhagat Bhalerao Bhandari Bharadwaj Bhardwaj Bhat Bhatia Bhatnagar Bhatt
Bhattacharya Bhavsar Bhoir Bhosale Bhosle Birajdar Biswas Borkar Bose Chaudhari Chaudhary Chaudhry Chauhan Chavan
Chawla Chopra Choudhary Choudhury Dalal Dalvi Damle Das Dasgupta Date Dave Deokar Desai Deshmukh Deshpande Dey Dhar
Dhawan Dhillon Dhole Dhumal Dixit Dogra Dsouza Dubey Dutt Dutta Dwivedi Farooqui Fernandes Fernandez Gaekwad Gaikwad
Gandhi Ganguly Garg Gavali Gawade Gawande Ghosh Ghule Gill Godbole Goel Gokhale Gomes Gore Gosavi Goswami Goyal
Grewal Gulati Gupta Hande Handa Hegde Hiremath Hussain Ingale Iyengar Iyer Jadhav Jagtap Jain Jaiswal Jha Jogi Joshi
Kadam Kakade Kale Kamat Kamble Kapoor Kapur Karve Kashyap Katkar Kaur Kedia Kelkar Khan Khandelwal Khanna Khatri
Khedkar Kohli Kolhe Koli Kori Kothari Krishnan Kshirsagar Kulkarni Kumar Kumari Kumbhar Kurane Lad Lahiri Landge
Lokhande Lonkar Mahajan Mahale Maheshwari Mali Malhotra Malik Mandal Mane Mathur Mehra Mehrotra Mehta Memon Menon
Mhatre Mirza Mishra Misra Mistry Mitra Modi Mohite Mokashi Mondal More Mote Mukherjee Mulla Munde Nadar Nagpal Naidu
Naik Nair Nalawade Nambiar Namdev Narang Nayak Nayar Negi Nikam Oberoi Pai Pandey Pandit Parab Parekh Parikh Parmar
Patel Pathak Pathan Patil Patwardhan Pawar Pednekar Pereira Pestonji Phadke Pillai Pingle Potdar Prabhu Prajapati
Prasad Puri Purohit Qureshi Rai Raje Rajput Raju Ramakrishnan Raman Rana Ranade Rane Rao Rastogi Rathi Rathod Rathore
Raut Rawat Ray Reddy Rizvi Rodrigues Roy Sabale Saini Salunkhe Salvi Samant Sanap Sandhu Sarkar Sathe Satpute Sawant
Saxena Sayyad Sayyed Sen Seth Sethi Shah Shaikh Sharma Shastri Shedge Sheikh Shelar Shetty Shinde Shirke Shukla Sidhu
Singh Singhal Sinha Siddiqui Sodhi Solanki Somani Soni Srivastava Sutar Syed Tamhane Tandon Tawde Thakkar Thakre
Thakur Thomas Thorat Tiwari Tomar Tripathi Trivedi Tyagi Upadhyay Vaidya Varghese Varma Vaze Venkatesan Verma Vyas
Wadekar Wagh Waghmare Walia Wankhede Yadav Zaveri
""".split()

# Capitalised words that end a name or are never part of one.
_NOT_NAMES = frozenset("""
the this that these those there then they he she it we you his her its their our my in on at by of for from to with
and or but as if when while after before during near into over under between about against without within
january february march april may june july august september october november december jan feb mar apr jun jul aug sep
sept oct nov dec monday tuesday wednesday thursday friday saturday sunday today yesterday
vehicle car bike truck auto phone mobile number numbers account bank police station section act code court case crime
fir report statement summary annexure exhibit page date time place name address age sex occupation signature
complainant accused suspect witness victim deceased informant applicant driver owner inspector constable officer
sub head senior junior assistant deputy superintendent commissioner magistrate advocate doctor judge shri smt sri
mr mrs ms miss dr adv prof kumari late india indian government state district city taluka village tehsil ward sector
north south east west central upper lower new old first second third one two three no yes note also however both
all any each some such other another same said above below following investigation evidence record records call calls
cctv sim imei otp upi atm gst pan aadhaar hindu muslim sikh christian male female years year months month days day
hours pm am hrs rs inr ltd pvt limited company
""".split())

_PLACE_END = frozenset("""
nagar road marg chowk street lane colony society building bridge tower towers station market bazaar bazar peth wadi
naka garden park temple mandir masjid mosque church hospital school college university hotel lodge dhaba godown
warehouse factory complex mall plaza chawl vihar puram pura pur bagh ghat gate circle junction terminus airport
stand depot port beach lake dam river hill fort camp cantonment area village phata sector gaon chawki
gymkhana ground stadium library office
""".split())

_ORG_END = frozenset("""
traders trading industries enterprises enterprise group agency agencies bureau corporation firm exim associates
services solutions store stores mart sons brothers motors travels transport logistics jewellers finance bank
stationers suppliers distributors dealers developers builders constructions contractors consultants textiles
garments electronics electricals hardware medicals medical pharma foods hotels restaurant exports imports tours
studio clinic mills
""".split())

_BEFORE = re.compile(
    r"(?:\b(?:mr|mrs|ms|miss|dr|shri|sri|smt|kum|kumari|adv|prof|late|md|mohd)\b\.?|"
    r"\b(?:accused|suspects?|complainant|witness|victim|deceased|informant|applicant|driver|owner|named|namely|alias|"
    r"brother|sister|father|mother|son|daughter|wife|husband|friend|associate|partner|nephew|uncle|cousin|"
    r"inspector|constable|psi|api|asi|person|man|woman|one|called|met|contacted|arrested|"
    r"[swdc]/o)\b(?: (?:is|was|of|by|as|no\.? ?\d+))?)[\s:,.\-]*$", re.I)
_AFTER = re.compile(
    r"^[\s,(]*(?:[swdc]/o|r/o|aged?\b|age[:\s]|alias\b|@|son of|daughter of|wife of|resident of|residing|"
    r"(?:has |had |then |also )?(?:stated|told|said|informed|deposed|confessed|admitted|alleged|identified|"
    r"called|telephoned|lodged|reported|lives|resides|absconded|fled|threatened|demanded|"
    r"was (?:arrested|seen|found|driving|carrying|identified|questioned|present|spotted|observed|sighted))\b)", re.I)

_WORD = r"(?:[A-Z][a-z]+|[A-Z]{3,}|[A-Z]\.)"
_RUN = re.compile(rf"(?<![A-Za-z0-9/&-])(?:{_WORD}|[A-Z])(?:[ \t]+(?:{_WORD}|[A-Z](?![A-Za-z])))*")
_PLACE_CUE = re.compile(
    r"\b(?:seen|found|spotted|observed|sighted|arrested|residing|resident|residents|lives?|living|located|situated|"
    r"met|held|stopped|parked|reached|arrived|waiting|present|r/o|came|went|raid|office|shop|house|flat)\b"
    r"[^.\n]{0,30}?\b(?:at|in|near|of|to|r/o)[ \t]+(?:the[ \t]+)?$|\br/o[ \t]+$", re.I)


class Found(NamedTuple):
    name: str
    start: int
    end: int
    confidence: float
    reason: str      # known_name | context | place


def _key(word: str) -> str:
    """Small spelling differences: Pawar/Pavar, Deepak/Dipak, Pooja/Puja."""
    w = word.lower().strip(".")
    for a, b in (("w", "v"), ("ee", "i"), ("oo", "u"), ("aa", "a"), ("ph", "f"), ("ksh", "x")):
        w = w.replace(a, b)
    return w


@lru_cache(maxsize=1)
def _known() -> tuple[dict[str, str], dict[str, str]]:
    first, last = {}, {}
    for n in FIRST_NAMES:
        first.setdefault(_key(n), n)
    for n in SURNAMES:
        last.setdefault(_key(n), n)
    return first, last


def _pieces(match: re.Match) -> list[list[tuple[str, int, int]]]:
    """Split a run of capitalised words at words that are never names."""
    pieces, piece = [], []
    for w in re.finditer(r"\S+", match.group(0)):
        word, at = w.group(0), match.start() + w.start()
        if word.lower().strip(".") in _NOT_NAMES:
            pieces.append(piece)
            piece = []
        else:
            piece.append((word, at, at + len(word)))
    return [p for p in (*pieces, piece) if p]


def _title(words) -> str:
    return " ".join(w if len(w.strip(".")) == 1 else w.capitalize() for w in words)


def find_english(text: str) -> tuple[list[Found], list[Found]]:
    """(people, places) named in Latin text."""
    first, last = _known()
    people, places = [], []
    for run in _RUN.finditer(text):
        for piece in _pieces(run):
            words = [w for w, _, _ in piece]
            start, end = piece[0][1], piece[-1][2]
            tail = words[-1].lower().strip(".")
            if tail in _ORG_END:
                continue
            before, after = text[max(0, start - 60):start], text[end:end + 40]
            full = [w for w in words if len(w.strip(".")) > 1]
            is_first = _key(words[0]) in first
            is_last = len(words) > 1 and _key(words[-1]) in last
            place_word = tail in _PLACE_END and len(words) > 1
            if not place_word and 2 <= len(words) <= 4 and full:
                cue = bool(_BEFORE.search(before)) or bool(_AFTER.search(after))
                if is_first and is_last:
                    people.append(Found(_title(words), start, end, 0.80 if cue else 0.75, "known_name"))
                    continue
                if (is_first or is_last) and (cue or not _PLACE_CUE.search(before)):
                    people.append(Found(_title(words), start, end, 0.75 if cue else 0.65, "known_name"))
                    continue
                if cue and len(full) == len(words) <= 3 and not _PLACE_CUE.search(before):
                    people.append(Found(_title(words), start, end, 0.60, "context"))
                    continue
            if len(words) <= 4 and (place_word or (_PLACE_CUE.search(before) and not (is_first and len(words) == 1))):
                places.append(Found(_title(words), start, end, 0.60, "place"))
    return people, places


# ------------------------------------------------- Hindi, Marathi and Urdu

_SCRIPT_WORD = re.compile(r"[\u0900-\u0963\u0970-\u097F]{2,}|[\u0621-\u065F\u066E-\u06D3\u06D5-\u06EF\u06FA-\u06FF]{2,}")
_SCRIPT_CUES = frozenset("""
श्री श्रीमती कुमारी सौ आरोपी अभियुक्त संदिग्ध संशयित गवाह साक्षीदार फिर्यादी शिकायतकर्ता पीड़ित पीडित मृतक मयत चालक
मालिक नाम नामक नावाचा नावाची पुत्र पुत्री पत्नी मुलगा मुलगी भाई भाऊ बहन बहीण मित्र
ملزم مشتبہ گواہ مدعی مقتول محترم محترمہ جناب نام نامی ولد بنت زوجہ بھائی بہن دوست ڈرائیور مالک
""".split())


def _skeleton(latin: str) -> str:
    """Consonants only. Urdu writes few vowels, and Hindi spellings add an
    "a" that English ones drop, so names are compared without vowels."""
    return re.sub(r"[aeiouyvw]", "", latin.lower().replace("ph", "f").replace("ee", "i"))


@lru_cache(maxsize=2)
def _script_index(urdu: bool) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    def index(names: list[str]) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for n in names:
            out.setdefault(_skeleton(n) if urdu else _loose(n), []).append(n)
        return out
    return index(FIRST_NAMES), index(SURNAMES)


def _loose(latin: str) -> str:
    """Devanagari keeps its vowels; the silent "a" and long i/e differ."""
    w = _key(latin).replace("e", "i")
    return w[:1] + re.sub(r"a", "", w[1:])


# How Urdu letters sound in the English spelling of names. The general
# transliteration drops the long "a", which is what tells Pawar from Puri.
_URDU = dict(zip("اآبپتٹثجچحخدڈذرڑزژسشصضطظعغفقکگلمنںوہھیےئؤءۂةكيى",
                 "a a b p t t s j c h kh d d z r r z z s sh s z t z a g f q k g l m n n u h h i e i u  h t k i a"
                 .replace("  ", " - ").split(" "))) | {"ء": ""}


def _urdu_sound(word: str) -> str:
    return "".join(_URDU.get(c, "") for c in word)


def _distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        row, last = [i], row
        for j, y in enumerate(b, 1):
            row.append(min(last[j] + 1, row[j - 1] + 1, last[j - 1] + (x != y)))
    return row[-1]


def _closest(names: list[str], latin: str) -> str:
    """The usual English spelling of a name written in another script.

    Salim, Salma and Aslam share their consonants, so the nearest spelling is
    taken. When none is near, the plain transliteration is kept: a wrong name
    would be worse than an unusual spelling."""
    def sound(word: str) -> str:
        return _key(word).replace("v", "u")  # one letter in Urdu

    far = {n: _distance(sound(n), sound(latin)) for n in names}
    best = min(names, key=far.get)
    rivals = [n for n in names if far[n] == far[best]]
    # Ahmad and Ahmed are one name in two spellings; Puri and Pawar are not.
    if far[best] <= 3 and all(_distance(n.lower(), best.lower()) <= 1 for n in rivals):
        return best
    return latin.capitalize()


# Marathi joins its case endings to the name: मुलाणीला, मुलाणीच्या
_ENDINGS = ("च्या", "सोबत", "कडे", "ने", "ला", "चा", "ची", "चे", "शी", "स")


def find_known(text: str, names) -> list[tuple[Found, str]]:
    """People the case already knows, written in Hindi, Marathi or Urdu.

    Any name will do, common or not: all its words have to sound the same and
    stand next to each other. Urdu leaves most vowels out, so there the plain
    consonants must agree and the sound must be close."""
    words = [(m.group(0), m.start(), m.end()) for m in _SCRIPT_WORD.finditer(text)]
    if not words:
        return []

    def same(written: str, name: str, last: bool) -> bool:
        if written[0] >= "\u0900":
            forms = [written] + [written[:-len(x)] for x in _ENDINGS if last and written.endswith(x) and len(written) - len(x) >= 3]
            return any(_loose(normalize_for_match(w)) == _loose(name) for w in forms)
        return _skeleton(normalize_for_match(written)) == _skeleton(name) and _distance(
            _key(_urdu_sound(written)), _key(name)) <= 2

    found: list[tuple[Found, str]] = []
    for name in sorted({n for n in names if n.isascii()}, key=lambda n: (-len(n), n)):
        parts = [p for p in re.findall(r"[A-Za-z]+", name)]
        if len(parts) < 2 or min(map(len, parts)) < 3 or sum(len(_skeleton(p)) for p in parts) < 4:
            continue  # an initial, or too short to be sure
        for i in range(len(words) - len(parts) + 1):
            run = words[i:i + len(parts)]
            if any(text[a[2]:b[1]].strip() for a, b in zip(run, run[1:])):
                continue
            start, end = run[0][1], run[-1][2]
            if all(same(w[0], p, p is parts[-1]) for w, p in zip(run, parts)) and not any(
                    f.start < end and start < f.end for f, _ in found):
                found.append((Found(name, start, end, 0.80, "known_in_case"), text[start:end]))
    return sorted(found, key=lambda x: x[0].start)


def find_script(text: str, lang: str, stopwords: frozenset) -> list[tuple[Found, str]]:
    """People in Hindi (hi), Marathi (mr) or Urdu (ur) text, each with the
    name as written. The name itself is given in its usual English spelling,
    so that it is the same person as in an English document."""
    urdu = lang == "ur"
    first, last = _script_index(urdu)
    fold = _skeleton if urdu else _loose
    words = [(m.group(0), m.start(), m.end()) for m in _SCRIPT_WORD.finditer(text)]
    latin = [normalize_for_match(w) for w, _, _ in words]
    heard = [_urdu_sound(w) for w, _, _ in words] if urdu else latin
    found: list[tuple[Found, str]] = []
    i = 0
    while i < len(words) - 1:
        (w1, s1, e1), (w2, s2, e2) = words[i], words[i + 1]
        # the two words must stand next to each other
        if text[e1:s2].strip() or w1 in stopwords or w2 in stopwords or w1 in _SCRIPT_CUES or w2 in _SCRIPT_CUES:
            i += 1
            continue
        k1, k2 = fold(latin[i]), fold(latin[i + 1])
        given = _closest(first[k1], heard[i]) if len(k1) >= 2 and k1 in first else None
        family = next((_closest(known[k2], heard[i + 1]) for known in (last, first) if k2 and k2 in known), None)
        cue = i > 0 and words[i - 1][0] in _SCRIPT_CUES and not text[words[i - 1][2]:s1].strip(" :,.-")
        sure = bool(given and family) and len(k1) + len(k2) >= 4
        if sure or (cue and (given or family)) or (cue and not urdu):
            name = " ".join((given or latin[i].capitalize(), family or latin[i + 1].capitalize()))
            confidence = 0.70 if sure and cue else 0.65 if sure else 0.55
            found.append((Found(name, s1, e2, confidence, "known_name" if sure else "context"), text[s1:e2]))
            i += 2
        else:
            i += 1
    return found
