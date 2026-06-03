import json
import boto3
import requests
import os

SERPER_API_KEY = os.environ["SERPER_API_KEY"]

bedrock = boto3.client(
    "bedrock-runtime",
    region_name="us-east-1"
)

def lambda_handler(event, context):

    try:

        city = event.get("city")

        if not city:
            return {
                "statusCode": 400,
                "body": json.dumps({
                    "error": "city is required"
                })
            }

        # Search hotels

        search_response = requests.post(
            "https://google.serper.dev/search",
            headers={
                "X-API-KEY": SERPER_API_KEY,
                "Content-Type": "application/json"
            },
            json={
                "q": f"hotels in {city} with price per night"
            },
            timeout=20
        )

        search_results = search_response.json()

        prompt = f"""
You are a hotel search assistant.

Using the search results below, extract hotels and approximate prices.

Return ONLY valid JSON.

Format:

{{
  "city": "{city}",
  "hotels": [
    {{
      "hotel_name": "",
      "approx_price_per_night": ""
    }}
  ]
}}

Search Results:

{json.dumps(search_results)}
"""

        response = bedrock.invoke_model(
            modelId="openai.gpt-oss-safeguard-120b",
            body=json.dumps({
                "input": prompt
            })
        )

        response_body = json.loads(
            response["body"].read()
        )

        return {
            "statusCode": 200,
            "body": json.dumps(response_body)
        }

    except Exception as e:

        return {
            "statusCode": 500,
            "body": json.dumps({
                "error": str(e)
            })
        }