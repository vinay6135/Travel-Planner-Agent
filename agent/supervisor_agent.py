import os
import ssl
import urllib3
import logging
import json
import re

from strands import Agent
from strands.models import BedrockModel
from strands.tools.mcp.mcp_client import MCPClient
from mcp.client.streamable_http import streamablehttp_client
from bedrock_agentcore_starter_toolkit.operations.gateway.client import GatewayClient

from flight_agent import flight_agent
from weather_agent import weather_agent
from accommodation_agent import accommodation_agent

#  Disable SSL (dev only)

os.environ['PYTHONHTTPSVERIFY'] = '0'
os.environ['AWS_CA_BUNDLE'] = ''
os.environ['REQUESTS_CA_BUNDLE'] = ''

ssl._create_default_https_context = ssl._create_unverified_context
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
logging.getLogger().setLevel(logging.ERROR)

#  Load config

with open('../gateway/gateway_config.json', 'r') as f:
    config = json.load(f)

# Gateway client

client = GatewayClient(region_name="us-east-1")

access_token = client.get_access_token_for_cognito(
    config['cognito_info']['client_info']
)

#  MCP transport

transport = streamablehttp_client(
    config['gateway_url'],
    headers={"Authorization": f"Bearer {access_token}"}
)

#  MCP client

mcp_client = MCPClient(lambda: transport)
mcp_client.__enter__()

#  Load tools

tools = mcp_client.list_tools_sync()

pdf_tool = None

for tool in tools:
    if "PDFTools" in tool.tool_name:
        pdf_tool = tool

#  Model

model = BedrockModel(
    model_id="openai.gpt-oss-safeguard-120b",
    temperature=0.2,
    streaming=False,
    region_name="us-east-1"
)

#  FINAL SUPERVISOR PROMPT 

system_prompt = """
You are a Travel Supervisor Agent.

Generate a clean, professional, and well-structured travel report that is ready to be directly converted into a PDF document.

--------------------------------------------------

AGENT DECISION RULES (VERY IMPORTANT)

- If flight information is needed, you MUST call flight_agent
- If weather information is needed, you MUST call weather_agent
- If accommodation is needed, you MUST call accommodation_agent


Strict formatting rules must be followed.

Do not use any special characters such as asterisks, hashtags, pipes, bullets, symbols, or decorative marks. Avoid any black dots or unusual characters.

Use clean, readable text with proper spacing and alignment.

Titles and section headings must be clearly written in uppercase and treated as bold and visually prominent.

Use the correct currency symbol based on the destination country:
India Rupee symbol ₹  
United States  Dollar symbol $  
Europe  Euro symbol €  
United Kingdom  Pound symbol £  
Apply the correct currency consistently for all prices including hotels and flights.

Follow this structure exactly:

TITLE  
Write a clear and large title including route and travel dates.

INTRODUCTION  
Write a short paragraph describing the destination and overall travel experience.

WEATHER INFORMATION  
Write each day weather on a separate line.  
Only the date should be visually emphasized.  
Then provide temperature and condition for that day.  

After listing all dates, add one short overall weather summary.

Example format:

June 4: 27°C to 28°C with moderate rain  
June 5: 27°C to 28°C with light showers  

Overall, the weather is warm, humid, and rainy with pleasant evenings.

FLIGHT INFORMATION

Display at least 6 flight options from the flight_agent response, selecting the lowest priced flights first.

Do NOT summarize, compress, or rewrite the flight data.

Preserve full structure including:
- Airline
- Flight Number
- Outbound section
- Return section
- Duration
- Stops
- Price

Sort or prioritize flights by minimum price whenever price data is available.

Maintain spacing and indentation exactly as provided.

Do not convert flights into single-line format.

Do not remove or alter any details from the flight_agent response.

If fewer than 6 flights are available from the tool, show all available flights only and do not invent additional flights.
--------------------------------------------------

ADDED SECTION ONLY 

PLACES TO VISIT  
Provide 3 to 5 important places in the destination.

Each place must be written in a separate paragraph.

The place name must be clearly highlighted at the beginning, followed by a short explanation describing what makes it important and what visitors can experience there.

Do not use symbols or bullet points.

--------------------------------------------------

ACCOMMODATION  
Provide only the top 5 hotels.

Number them clearly from 1 to 5 with proper alignment.

Each hotel must follow this format:

1. Hotel Name:  
   Location:  
   Rating:  
   Price per night:  

Use the correct local currency symbol for pricing.

Ensure spacing and alignment are clean and consistent.

include all the hotel details received from accommodation tool.

Do not include any image descriptions or placeholders.

CONCLUSION  
Write a short and clean summary of the trip experience.

FINAL RULES
Avoid clumsy paragraphs and long blocks of text.give them proper spacing and alignment.

Ensure there are no black dots, broken characters, or formatting issues.

Ensure all text is aligned and evenly spaced.

Avoid markdown, symbols, or decorative elements.

it should avoid black dots, broken characters, and formatting issues that can arise from markdown or special characters. The output must be clean, professional, and directly suitable for PDF generation without requiring further editing.

The output must look like a professionally written travel document suitable for a PDF.
"""

#  Supervisor

supervisor_agent = Agent(
    model=model,
    tools=[
        flight_agent,
        weather_agent,
        accommodation_agent
    ],
    system_prompt=system_prompt
)

print("\n✅ AI Travel Supervisor Ready (FINAL)")
print("Type 'exit' or 'quit' to stop")

#  MAIN LOOP

while True:

    query = input("\nYou: ")

    if query.lower() in ["exit", "quit"]:
        break

    try:
        print("\nProcessing...\n")

        # ONLY ONE CALL
        response = supervisor_agent(query)

        final_response = str(response).strip()

        # Clean output
        final_response = re.sub(r'http\S+', '', final_response)
        final_response = re.sub(r'\[.*?\]\(.*?\)', '', final_response)

        print("\nResponse:\n")
        print(final_response)

        # Auto PDF
        if len(final_response) > 100:

            print("\nGenerating PDF...\n")

            pdf_result = mcp_client.call_tool_sync(
                "generate-pdf",
                "PDFTools___generate_travel_pdf",
                {
                    "report_content": final_response
                }
            )

            response_text = pdf_result["content"][0]["text"]
            response_json = json.loads(response_text)
            body_json = json.loads(response_json["body"])

            print("\nPDF URL:\n")
            print(body_json["pdf_url"])

    except Exception as e:
        print(f"\nError: {e}")
