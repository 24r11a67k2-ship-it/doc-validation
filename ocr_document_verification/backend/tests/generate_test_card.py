import argparse
from datetime import date
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent


def render_card(filename: str, record: dict[str, str]) -> Path:
    img = Image.new("RGB", (680, 420), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 26)
    except OSError:
        font = ImageFont.load_default()

    lines = [
        f"Name: {record['name']}",
        f"Age: {record['age']}",
        f"Email: {record['email']}",
        f"Phone Number: {record['phone_number']}",
        f"Date: {record['date']}",
    ]

    y = 40
    for line in lines:
        draw.text((40, y), line, fill=(20, 20, 20), font=font)
        y += 60

    output_path = BASE_DIR / filename
    img.save(output_path)
    return output_path


def prompt_value(label: str, default: str = "") -> str:
    prompt = f"{label} [{default}]: " if default else f"{label}: "
    entered = input(prompt).strip()
    return entered if entered else default


def collect_record(args: argparse.Namespace) -> dict[str, str]:
    today_str = date.today().isoformat()
    if args.name and args.age and args.email and args.phone:
        return {
            "name": args.name,
            "age": str(args.age),
            "email": args.email,
            "phone_number": args.phone,
            "date": args.date or today_str,
        }

    print("\nEnter values for the Reference Document (press Enter to keep default):")
    name = prompt_value("Name", args.name or "")
    while not name:
        name = prompt_value("Name (required)")

    age = prompt_value("Age", str(args.age or "25"))
    email = prompt_value("Email", args.email or f"{name.lower().replace(' ', '.')}@example.com")
    phone = prompt_value("Phone Number", args.phone or "9876543210")
    doc_date = prompt_value("Date (YYYY-MM-DD)", args.date or today_str)

    return {
        "name": name,
        "age": age,
        "email": email,
        "phone_number": phone,
        "date": doc_date,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Dynamically generate reference & verification PNGs.")
    parser.add_argument("--name", help="Full name")
    parser.add_argument("--age", help="Age (integer)")
    parser.add_argument("--email", help="Email address")
    parser.add_argument("--phone", help="Phone number")
    parser.add_argument("--date", help="Date (YYYY-MM-DD, defaults to today)")
    parser.add_argument(
        "--simulate-typo",
        action="store_true",
        help="Introduce a small typo in verification.png to test fuzzy review",
    )
    args = parser.parse_args()

    reference_record = collect_record(args)

    # Dynamically copy all reference fields into the verification record
    verification_record = dict(reference_record)
    if args.simulate_typo and len(verification_record["name"]) > 1:
        verification_record["name"] = verification_record["name"][:-1] + "x"

    ref_path = render_card("reference.png", reference_record)
    ver_path = render_card("verification.png", verification_record)

    print(f"\nSaved Reference:    {ref_path}")
    print(f"Saved Verification: {ver_path}")


if __name__ == "__main__":
    main()