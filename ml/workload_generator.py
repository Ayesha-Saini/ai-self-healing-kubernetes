import requests
import time
import random

URL = "http://localhost:8001/work"

print("Starting workload generator...")

try:
    while True:
        requests_count = random.randint(5, 25)

        for _ in range(requests_count):
            try:
                response = requests.get(URL, timeout=5)
                response.raise_for_status()
            except requests.RequestException as error:
                print(f"Request failed: {error}")

        print(f"Generated {requests_count} requests")
        time.sleep(2)

except KeyboardInterrupt:
    print("\nWorkload generator stopped.")
