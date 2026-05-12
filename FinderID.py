import re
import requests
from pathlib import Path


def extract_ids(text: str):
    ids = re.findall(r'mecz\.php\?id_mecz=(\d+)', text)
    if not ids:
        ids = re.findall(r'id_mecz=(\d+)', text)

    # fallback
    if not ids:
        ids = re.findall(r'\d{6,}', text)

    original_count = len(ids)
    unique_ids = list(dict.fromkeys(ids))
    duplicates_count = original_count - len(unique_ids)

    return unique_ids, original_count, duplicates_count


def get_html_from_file():
    file_path = input("Podaj nazwę pliku (np. meczid.html): ").strip()
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"Nie znaleziono pliku: {path}")

    return path.read_text(encoding="utf-8", errors="ignore")


def get_html_from_url():
    url = input("Podaj URL strony: ").strip()

    response = requests.get(url, timeout=20)
    response.raise_for_status()

    return response.text


print("Wklej jeden lub więcej URL-i (oddziel spacją lub Enterem):")

user_input = ""
while True:
    line = input().strip()
    if not line:
        break
    user_input += " " + line

urls = [u for u in user_input.strip().split() if u.startswith(("http://", "https://"))]

if not urls:
    print("Nie podano poprawnych URL-i")
    exit()

all_ids = []

for url in urls:
    try:
        print(f"Pobieram: {url}")
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        html = response.text

        ids, _, _ = extract_ids(html)
        all_ids.extend(ids)

    except Exception as e:
        print(f"Błąd przy {url}: {e}")

# usuwanie duplikatów między stronami
original_count = len(all_ids)
ids = list(dict.fromkeys(all_ids))
duplicates_count = original_count - len(ids)

formatted = f"ids = [{', '.join(ids)}]"

print(f"\nZnaleziono łącznie ID: {original_count}")
print(f"Unikalnych ID: {len(ids)}")
print(f"Duplikatów usunięto: {duplicates_count}")
print("\nZnalezione ID:")
print(formatted)

# zapis do pliku
output_path = Path("ids_output.py")
output_path.write_text(formatted + "\n", encoding="utf-8")

print(f"\nZapisano do: {output_path}")