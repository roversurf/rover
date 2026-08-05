import os
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import json
import asyncio
import glob
from lib.db import Database, get_db_connection

# POS Types to save.
# Proper nouns and names are STRICTLY rejected.
INVALID_POS = {"name", "proper_noun", "proper noun", "özel ad", "isim-özel", "symbol", "character"}

POS_TRANSLATIONS = {
    "tr": {"noun": "İsim", "verb": "Fiil", "adjective": "Sıfat", "adverb": "Zarf", "pronoun": "Zamir", "preposition": "Edat", "conjunction": "Bağlaç", "interjection": "Ünlem"},
    "en": {"noun": "Noun", "verb": "Verb", "adjective": "Adjective", "adverb": "Adverb", "pronoun": "Pronoun", "preposition": "Preposition", "conjunction": "Conjunction", "interjection": "Interjection"},
    "fr": {"noun": "Nom", "verb": "Verbe", "adjective": "Adjectif", "adverb": "Adverbe", "pronoun": "Pronom", "preposition": "Préposition", "conjunction": "Conjonction", "interjection": "Interjection"},
    "de": {"noun": "Substantiv", "verb": "Verb", "adjective": "Adjektiv", "adverb": "Adverb", "pronoun": "Pronomen", "preposition": "Präposition", "conjunction": "Konjunktion", "interjection": "Interjektion"},
    "es": {"noun": "Sustantivo", "verb": "Verbo", "adjective": "Adjetivo", "adverb": "Adverbio", "pronoun": "Pronombre", "preposition": "Preposición", "conjunction": "Conjunción", "interjection": "Interjección"},
    "it": {"noun": "Sostantivo", "verb": "Verbo", "adjective": "Aggettivo", "adverb": "Avverbio", "pronoun": "Pronome", "preposition": "Preposizione", "conjunction": "Congiunzione", "interjection": "Interiezione"},
    "pt": {"noun": "Substantivo", "verb": "Verbo", "adjective": "Adjetivo", "adverb": "Advérbio", "pronoun": "Pronome", "preposition": "Preposição", "conjunction": "Conjunção", "interjection": "Interjeição"},
    "nl": {"noun": "Zelfstandig naamwoord", "verb": "Werkwoord", "adjective": "Bijvoeglijk naamwoord", "adverb": "Bijwoord", "pronoun": "Voornaamwoord", "preposition": "Voorzetsel", "conjunction": "Voegwoord", "interjection": "Tussenwerpsel"},
    "ru": {"noun": "Существительное", "verb": "Глагол", "adjective": "Прилагательное", "adverb": "Наречие", "pronoun": "Местоимение", "preposition": "Предлог", "conjunction": "Союз", "interjection": "Междометие"},
    "el": {"noun": "Ουσιαστικό", "verb": "Ρήμα", "adjective": "Επίθετο", "adverb": "Επίρρημα", "pronoun": "Αντωνυμία", "preposition": "Πρόθεση", "conjunction": "Σύνδεσμος", "interjection": "Επιφώνημα"},
    "pl": {"noun": "Rzeczownik", "verb": "Czasownik", "adjective": "Przymiotnik", "adverb": "Przysłówek", "pronoun": "Zaimek", "preposition": "Przyimek", "conjunction": "Spójnik", "interjection": "Wykrzyknik"},
    "cs": {"noun": "Podstatné jméno", "verb": "Sloveso", "adjective": "Přídavné jméno", "adverb": "Příslovce", "pronoun": "Zájmeno", "preposition": "Předložka", "conjunction": "Spojka", "interjection": "Citoslovce"},
    "id": {"noun": "Nomina", "verb": "Verba", "adjective": "Adjektiva", "adverb": "Adverbia", "pronoun": "Pronomina", "preposition": "Preposisi", "conjunction": "Konjungsi", "interjection": "Interjeksi"},
    "ms": {"noun": "Kata Nama", "verb": "Kata Kerja", "adjective": "Kata Adjektif", "adverb": "Kata Adverba", "pronoun": "Kata Ganti Nama", "preposition": "Kata Sendi Nama", "conjunction": "Kata Hubung", "interjection": "Kata Seru"},
    "vi": {"noun": "Danh từ", "verb": "Động từ", "adjective": "Tính từ", "adverb": "Trạng từ", "pronoun": "Đại từ", "preposition": "Giới từ", "conjunction": "Liên từ", "interjection": "Thán từ"},
    "ja": {"noun": "名詞", "verb": "動詞", "adjective": "形容詞", "adverb": "副詞", "pronoun": "代名詞", "preposition": "前置詞", "conjunction": "接続詞", "interjection": "感動詞"},
    "ko": {"noun": "명사", "verb": "동사", "adjective": "형용사", "adverb": "부사", "pronoun": "대명사", "preposition": "전치사", "conjunction": "접속사", "interjection": "감탄사"},
    "th": {"noun": "คำนาม", "verb": "คำกริยา", "adjective": "คำคุณศัพท์", "adverb": "คำกริยาวิเศษณ์", "pronoun": "คำสรรพนาม", "preposition": "คำบุพบท", "conjunction": "คำสันธาน", "interjection": "คำอุทาน"},
    "ku": {"noun": "Navdêr", "verb": "Lêker", "adjective": "Rengdêr", "adverb": "Hoker", "pronoun": "Cînav", "preposition": "Daçek", "conjunction": "Gihanek", "interjection": "Baneşan"}
}

def translate_pos(pos, lang_code):
    pos_lower = pos.lower().strip()
    
    abbrev_map = {
        "adj": "adjective",
        "adv": "adverb",
        "intj": "interjection",
        "pron": "pronoun",
        "prep": "preposition",
        "conj": "conjunction",
        "det": "determiner",
        "num": "numeral"
    }
    if pos_lower in abbrev_map:
        pos_lower = abbrev_map[pos_lower]
        
    if lang_code in POS_TRANSLATIONS and pos_lower in POS_TRANSLATIONS[lang_code]:
        return POS_TRANSLATIONS[lang_code][pos_lower]
    return pos_lower.capitalize()

async def init_db():
    await Database.init_pool()
    async with get_db_connection() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS dictionary (
                word text,
                lang_code text,
                pos text,
                phonetic text,
                etymology text,
                senses jsonb,
                PRIMARY KEY (word, lang_code, pos)
            )
        """)

def extract_phonetic(sounds):
    # Find the most appropriate pronunciation (IPA)
    for s in sounds:
        if 'ipa' in s:
            return s['ipa']
        if 'enpr' in s:
            return s['enpr']
    return ""

async def process_file(filepath, conn):
    filename = os.path.basename(filepath)
    is_global = filename.lower() == "global.jsonl"
    print(f"[{filename}] Reading...")
    
    batch = []
    count = 0
    inserted = 0
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                count += 1
                try:
                    data = json.loads(line)
                except:
                    continue
                
                word = data.get("word", "").strip()
                if not word: continue
                
                # Capitalization logic could indicate proper nouns,
                # However, strictly reject based on pos.
                pos = data.get("pos", "").lower().strip()
                if pos in INVALID_POS:
                    continue
                
                lang_code = data.get("lang_code", "")
                
                # If the file is global.jsonl, ONLY save English (en)!
                # Because other languages will be read from their native .jsonl files.
                if is_global and lang_code != "en":
                    continue
                
                # Max 3 senses will be saved
                raw_senses = data.get("senses", [])
                senses = []
                for s in raw_senses:
                    if len(senses) >= 3:
                        break
                        
                    glosses = s.get("glosses", s.get("raw_glosses", []))
                    if not glosses:
                        continue
                        
                    # Example sentences
                    examples = []
                    for ex in s.get("examples", []):
                        if "text" in ex:
                            examples.append(ex["text"])
                            
                    senses.append({
                        "definition": glosses[0],
                        "examples": examples
                    })
                
                if not senses:
                    continue
                
                etymology = data.get("etymology_text", "")
                phonetic = extract_phonetic(data.get("sounds", []))
                
                final_pos = translate_pos(data.get("pos", pos), lang_code)
                
                batch.append((
                    word, 
                    lang_code, 
                    final_pos, 
                    phonetic, 
                    etymology, 
                    json.dumps(senses)
                ))
                
                if len(batch) >= 2000:
                    await conn.executemany("""
                        INSERT INTO dictionary (word, lang_code, pos, phonetic, etymology, senses)
                        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                        ON CONFLICT (word, lang_code, pos) DO UPDATE SET
                            phonetic = EXCLUDED.phonetic,
                            etymology = EXCLUDED.etymology,
                            senses = EXCLUDED.senses
                    """, batch)
                    inserted += len(batch)
                    batch = []
                    print(f"[{filename}] {inserted} words inserted/updated in database...")
            
            # Insert remaining batch
            if batch:
                await conn.executemany("""
                    INSERT INTO dictionary (word, lang_code, pos, phonetic, etymology, senses)
                    VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                    ON CONFLICT (word, lang_code, pos) DO UPDATE SET
                        phonetic = EXCLUDED.phonetic,
                        etymology = EXCLUDED.etymology,
                        senses = EXCLUDED.senses
                """, batch)
                inserted += len(batch)

        print(f"[{filename}] COMPLETED! Total words inserted: {inserted}\n")
    except Exception as e:
        print(f"[{filename}] ERROR: {e}")

async def main():
    await init_db()
    folder_path = r"C:\Users\fazli\Desktop\rover\data\dictionary"
    
    # Find all JSONL files
    files = glob.glob(os.path.join(folder_path, "*.jsonl"))
    
    # Move global.jsonl to the end! Insert native languages first, then fallback to english global.
    global_file = None
    other_files = []
    for f in files:
        if "global.jsonl" in f.lower():
            global_file = f
        else:
            other_files.append(f)
            
    async with get_db_connection() as conn:
        for f in other_files:
            await process_file(f, conn)
        
        if global_file:
            await process_file(global_file, conn)

if __name__ == "__main__":
    asyncio.run(main())
