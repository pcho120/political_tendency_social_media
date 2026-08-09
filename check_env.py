# check_env.py — run before any pipeline script
from api_keys import SERPER_API_KEY, TWITTER_BEARER_TOKEN, ANTHROPIC_API_KEY

def main():
    issues = []
    if "YOUR_" in SERPER_API_KEY:
        issues.append("SERPER_API_KEY is placeholder")
    if "YOUR_" in TWITTER_BEARER_TOKEN:
        issues.append("TWITTER_BEARER_TOKEN is placeholder")
    if "YOUR_" in ANTHROPIC_API_KEY:
        issues.append("ANTHROPIC_API_KEY is placeholder")
    if issues:
        print("WARNING: The following API keys are not configured:")
        for i in issues:
            print(f"  - {i}")
        print("Edit api_keys.py and replace placeholder values before running pipeline scripts.")
    else:
        print("All API keys configured OK.")

if __name__ == "__main__":
    main()
