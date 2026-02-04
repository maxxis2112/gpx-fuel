import requests
from bs4 import BeautifulSoup
import pdfplumber
import re
import io
from typing import Tuple

FUEL_TYPE_DEFAULT = "95 ULP"
REGION_DEFAULT = "inland"

DMRE_URL = "https://www.dmre.gov.za/energy-resources/energy-sources/pretoleum/fuel-prices"


def get_petrol_95_price_r_per_l(region: str) -> Tuple[float, str]:
    """
    Fetch current petrol 95 ULP price for South Africa.
    
    Args:
        region: 'inland' or 'coastal'
    
    Returns:
        tuple of (price_r_per_l, source_label)
    
    Raises:
        RuntimeError: if fetching or parsing fails
    """
    region = region.lower()
    if region not in ['inland', 'coastal']:
        raise RuntimeError(f"Invalid region: {region}. Must be 'inland' or 'coastal'.")
    
    # Step 1: Download HTML
    try:
        resp = requests.get(DMRE_URL, timeout=10)
        resp.raise_for_status()
    except Exception as e:
        raise RuntimeError(f"Failed to fetch DMRE page: {e}")
    
    # Step 2: Parse HTML and find PDF link
    soup = BeautifulSoup(resp.text, 'html.parser')
    pdf_links = []
    
    for link in soup.find_all('a', href=True):
        href = link['href']
        if 'Breakdown-of-Prices' in href or 'breakdown-of-prices' in href.lower():
            if href.endswith('.pdf'):
                # Make absolute URL if needed
                if not href.startswith('http'):
                    if href.startswith('/'):
                        base_url = 'https://www.dmre.gov.za'
                        href = base_url + href
                    else:
                        href = DMRE_URL + '/' + href
                pdf_links.append(href)
    
    if not pdf_links:
        raise RuntimeError("No PDF link found with 'Breakdown-of-Prices' on DMRE page.")
    
    # Choose the most likely latest PDF (prefer one with newer year/month if detectable)
    pdf_url = _select_latest_pdf(pdf_links)
    
    # Step 3: Download PDF
    try:
        pdf_resp = requests.get(pdf_url, timeout=15)
        pdf_resp.raise_for_status()
        pdf_bytes = pdf_resp.content
    except Exception as e:
        raise RuntimeError(f"Failed to download PDF from {pdf_url}: {e}")
    
    # Step 4: Extract text from first 2-4 pages
    text = ""
    try:
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            pages_to_read = min(4, len(pdf.pages))
            for i in range(pages_to_read):
                page_text = pdf.pages[i].extract_text()
                if page_text:
                    text += page_text + "\n"
    except Exception as e:
        raise RuntimeError(f"Failed to extract text from PDF: {e}")
    
    if not text:
        raise RuntimeError("No text extracted from PDF.")
    
    # Step 5: Parse value for petrol 95 ULP
    price_cents = _parse_petrol_95_price(text, region)
    if price_cents is None:
        raise RuntimeError(f"Could not parse petrol 95 ULP price for {region} from PDF.")
    
    price_r = price_cents / 100.0
    source_label = f"DMRE (95 ULP {region})"
    
    return price_r, source_label


def _select_latest_pdf(pdf_links: list) -> str:
    """
    Select the most likely latest PDF from a list of links.
    Prefer links with newer year/month if detectable.
    """
    # Try to extract year and month from URLs
    scored_links = []
    for link in pdf_links:
        year_match = re.search(r'20(\d{2})', link)
        month_match = re.search(r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)', link, re.IGNORECASE)
        
        year = int(year_match.group(1)) if year_match else 0
        month_map = {
            'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
            'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
        }
        month = month_map.get(month_match.group(1).lower(), 0) if month_match else 0
        
        score = year * 100 + month
        scored_links.append((score, link))
    
    # Return link with highest score
    scored_links.sort(reverse=True)
    return scored_links[0][1]


def _parse_petrol_95_price(text: str, region: str) -> float:
    """
    Parse petrol 95 ULP price from PDF text.
    Returns price in cents per litre, or None if not found.
    """
    # Normalize text: collapse whitespace
    text = re.sub(r'\s+', ' ', text)
    
    # Look for patterns like:
    # "95 ULP ... Inland ... 2350.00" or similar
    # "Petrol 95 ... inland ... 2350"
    # Be flexible with case and spacing
    
    # Strategy: find lines containing "95" and "ULP" or "petrol 95"
    # then find the price for the specified region
    
    lines = text.split('\n')
    
    # Look for a table-like structure or keyword patterns
    # Common format: "Petrol 95 (ULP) Inland 2350.00 c/l"
    
    region_pattern = region  # 'inland' or 'coastal'
    
    # Try multiple patterns
    patterns = [
        # Pattern 1: "95 ULP ... inland ... <price>"
        rf'95\s*ULP.*?{region_pattern}.*?(\d{{3,4}}[\.,]?\d{{0,2}})\s*c',
        # Pattern 2: "Petrol 95 ... inland ... <price>"
        rf'Petrol\s*95.*?{region_pattern}.*?(\d{{3,4}}[\.,]?\d{{0,2}})',
        # Pattern 3: "inland ... 95 ... <price>"
        rf'{region_pattern}.*?95.*?(\d{{3,4}}[\.,]?\d{{0,2}})',
        # Pattern 4: More general
        rf'95.*?{region_pattern}.*?(\d{{4}}[\.,]?\d{{0,2}})',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            price_str = match.group(1).replace(',', '.')
            try:
                price = float(price_str)
                # Sanity check: price should be between 1000 and 4000 cents
                if 1000 <= price <= 4000:
                    return price
            except ValueError:
                continue
    
    # If no match found, try a more aggressive search
    # Find all numbers that look like prices (4 digits, possibly with decimal)
    # near the region keyword
    region_idx = text.lower().find(region_pattern)
    if region_idx >= 0:
        # Look in a window around the region keyword
        window_start = max(0, region_idx - 200)
        window_end = min(len(text), region_idx + 200)
        window = text[window_start:window_end]
        
        # Find all 4-digit numbers (potential prices)
        price_matches = re.findall(r'\b(\d{4}[\.,]?\d{0,2})\b', window)
        for price_str in price_matches:
            price_str = price_str.replace(',', '.')
            try:
                price = float(price_str)
                if 1000 <= price <= 4000:
                    return price
            except ValueError:
                continue
    
    return None

