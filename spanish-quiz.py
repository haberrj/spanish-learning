import csv
import random
import unicodedata

def remove_accents(input_str):
    """Remove accents for comparison."""
    nfkd = unicodedata.normalize("NFKD", input_str)
    return "".join([c for c in nfkd if not unicodedata.combining(c)])


def load_words(filename):
    """Load CSV into a list of dictionaries."""
    words = []
    with open(filename, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            words.append({
                "rank": int(row["\ufeffRank"]),
                "spanish": row["Word"],
                "english": row["Translation"]
            })
    return words


def quiz(words, direction="es-en"):
    """Run the quiz."""
    wrong = []
    correct_count = 0

    # Shuffle questions
    random.shuffle(words)

    for entry in words:
        spanish = entry["spanish"]
        english = entry["english"]

        if direction == "es-en":
            question = spanish
            answer = english
        else:
            question = english
            answer = spanish

        user_input = input(f"Translate '{question}': ").strip()

        # Accent-insensitive comparison
        if remove_accents(user_input.lower()) == remove_accents(answer.lower()):
            print("✅ Correct!\n")
            correct_count += 1
        else:
            print(f"❌ Wrong! Correct answer: {answer}\n")
            wrong.append({
                "rank": entry["rank"],
                "spanish": spanish,
                "english": english
            })

    return correct_count, wrong


def save_wrong_as_csv(wrong_list, filename="wrong_answers.csv"):
    """Save wrong answers into a CSV file."""
    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["rank", "spanish", "english"])
        writer.writeheader()
        writer.writerows(wrong_list)
    print(f"❗ Wrong answers saved to {filename}")


def load_wrong_answers(filename="wrong_answers.csv"):
    """Load previously wrong answers if the file exists."""
    try:
        wrong = []
        with open(filename, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                wrong.append({
                    "rank": int(row["rank"]),
                    "spanish": row["spanish"],
                    "english": row["english"]
                })
        return wrong
    except FileNotFoundError:
        print("⚠️ No wrong_answers.csv found yet.")
        return []


def main():
    """Main function"""
    print("📘 Spanish Learning Quiz")
    print("1 = Spanish → English")
    print("2 = English → Spanish")
    print("3 = Practice ONLY wrong answers")
    mode = input("Choose mode (1/2/3): ").strip()

    direction = "es-en" if mode == "1" else "en-es"

    # Load full list
    words = load_words("spanish-words.csv")


    if mode == "3":
        direction = "es-en"  # or allow user to pick later if you want
        wrong_words = load_wrong_answers()
        if not wrong_words:
            print("No wrong answers stored yet. Run a regular quiz first!")
            return

        print(f"\nStarting quiz with {len(wrong_words)} previously incorrect words...\n")
        correct, wrong = quiz(wrong_words, direction)

        print("===== RESULTS =====")
        print(f"Correct: {correct}")
        print(f"Wrong: {len(wrong)}")

        if wrong:
            print("\nWords you got wrong:")
            for w in wrong:
                print(f"{w['rank']}: {w['spanish']} = {w['english']}")

            save_wrong_as_csv(wrong, "wrong_answers.csv")

        print("\n🎉 Finished wrong‑answer practice!")
        return  # End program after this mode

    # How many words to include
    max_rank = int(input("How many words (from rank 1 to ...): ").strip())
    words_subset = [w for w in words if w["rank"] <= max_rank]

    print(f"\nStarting quiz with {len(words_subset)} words...\n")

    correct, wrong = quiz(words_subset, direction)

    print("===== RESULTS =====")
    print(f"Correct: {correct}")
    print(f"Wrong: {len(wrong)}")

    if wrong:
        print("\nWords you got wrong:")
        for w in wrong:
            print(f"{w['rank']}: {w['spanish']} = {w['english']}")

        save_wrong_as_csv(wrong, "wrong_answers.csv")

    print("\n🎉 Quiz finished! Keep practicing!")


if __name__ == "__main__":
    main()
