import time, logging, requests

QUOTE_ASSET = "USDC"

COLLATERAL_ALLOWLIST = {
    "wstETH",
}

""" WETH COLLATERAL ALLOWLIST """
"""

    "WETH", "WBTC", "wstETH", "cbBTC", "ETH+",  # high weight
    "weETH", "ezETH", "rsETH" #med weight
    #"LBTC", "tBTC"           # low weight

"""
""" USDC   COLLATERAL ALLOWLIST """
"""
    "wstETH",
    "WBTC",
    "cbBTC",
    "wstETH",
    "WBTC",
    "ETH+",
    "weETH",
    "LBTC",
    "tBTC",
"""

""" EURC COLLATERAL ALLOWLIST """
"""
    "WETH", "WBTC", "wstETH"
"""

""" USDC ARB COLLATERAL ALLOWLIST """
"""
    "wstETH",
    "WETH",
    "syrupUSDC",
    "weETH",
    "sUSDe",
    "sUSDS",
    "wstUSR"
"""

GQL_ENDPOINT = "https://api.morpho.org/graphql"
SESSION = requests.Session()

def gql(query: str, variables: dict | None = None, max_retries: int = 5):
    payload = {"query": query, "variables": variables or {}}
    for attempt in range(max_retries):
        r = SESSION.post(GQL_ENDPOINT, json=payload, timeout=30)
        if r.status_code == 200:
            data = r.json()
            if "errors" in data:
                raise RuntimeError(data["errors"])
            return data["data"]
        if r.status_code in (429, 500, 502, 503, 504):
            sleep = 2 ** attempt
            logging.warning("GraphQL %s, retrying in %ss", r.status_code, sleep)
            time.sleep(sleep)
            continue
        r.raise_for_status()

# Markets query for Ethereum mainnet only
MARKETS_QUERY = """
query ($first:Int!) {
  markets(
    first: $first
    orderBy: SupplyAssetsUsd
    orderDirection: Desc
    where: { chainId_in: [1] }
  ) {
    items {
      uniqueKey
      loanAsset { address symbol decimals }
      collateralAsset { address symbol decimals }
      lltv
      irmAddress
      oracleAddress
      state { 
        borrowAssets 
        supplyAssets 
        fee 
        utilization 
        supplyApy
        borrowApy
      }
    }
  }
}
"""

def fetch_all_whitelisted_markets():
    """Fetch all markets for Ethereum mainnet."""
    first = 100
    out = []
    
    try:
        print("Querying markets for Ethereum mainnet...")
        data = gql(MARKETS_QUERY, {"first": first})
        
        if not data:
            print(f"ERROR: No data returned from GraphQL query")
            return out
            
        markets = data.get("markets", {})
        if not markets:
            print(f"ERROR: No 'markets' key in response. Response keys: {list(data.keys())}")
            return out
            
        items = markets.get("items", [])
        
        if items:
            out.extend(items)
            print(f"✓ Successfully fetched {len(items)} markets for Ethereum mainnet")
        else:
            print(f"⚠ No markets returned (query succeeded but returned empty)")
            
    except Exception as e:
        print(f"✗ ERROR fetching markets: {e}")
        import traceback
        traceback.print_exc()
    
    return out

def filter_loan_asset_and_my_collateral(markets, loan_asset_symbol: str):
    keep = []
    for m in markets:
        # Check if loanAsset and collateralAsset exist and are not None
        if not m.get("loanAsset") or not m.get("collateralAsset"):
            continue
        
        loan_sym = m["loanAsset"]["symbol"]
        coll_sym = m["collateralAsset"]["symbol"]
        
        # Check if borrow > 0
        borrow_amount = m.get("state", {}).get("borrowAssets", "0")
        try:
            borrow_amount = float(borrow_amount)
        except (ValueError, TypeError):
            borrow_amount = 0.0
        if borrow_amount <= 0:
            continue
        
        if loan_sym == loan_asset_symbol and coll_sym in COLLATERAL_ALLOWLIST:
            keep.append(m)
    return keep

def get_whitelisted_markets(loan_asset_symbol: str = QUOTE_ASSET):
    #logging.basicConfig(level=logging.INFO)
    all_wl_markets = fetch_all_whitelisted_markets()
    print(f"Total Ethereum mainnet markets fetched: {len(all_wl_markets)}")
    
    # Deduplicate by uniqueKey to avoid duplicates in the original data
    seen_keys = set()
    unique_all_wl_markets = []
    for m in all_wl_markets:
        if m['uniqueKey'] not in seen_keys:
            seen_keys.add(m['uniqueKey'])
            unique_all_wl_markets.append(m)
    
    print(f"Total unique Ethereum mainnet markets after deduplication: {len(unique_all_wl_markets)}")
    
    # Show all markets with the specified loan asset
    loan_asset_markets = []
    for m in unique_all_wl_markets:
        if m.get("loanAsset") and m["loanAsset"]["symbol"] == loan_asset_symbol:
            loan_asset_markets.append(m)
    print(f"Total {loan_asset_symbol} loan markets: {len(loan_asset_markets)}")
    
    mine = filter_loan_asset_and_my_collateral(unique_all_wl_markets, loan_asset_symbol)
    
    print(f"Found {len(mine)} unique {loan_asset_symbol}-loan markets on Ethereum mainnet for your collateral set:\n")
    
    for m in mine:
        loan = m["loanAsset"]["symbol"]; coll = m["collateralAsset"]["symbol"]
        util = m["state"]["utilization"]
        supply_apy = m["state"]["supplyApy"]
        borrow_apy = m["state"]["borrowApy"]
        print(f"• {m['uniqueKey']}")
        print(f"    Pair: {coll} (collateral) / {loan} (loan)")
        print(f"    LLTV: {m['lltv']}")
        print(f"    Utilisation: {util:.2%}   Supply: {m['state']['supplyAssets']}   Borrow: {m['state']['borrowAssets']}")
        print(f"    Supply APY: {supply_apy:.2%}   Borrow APY: {borrow_apy:.2%}")
        print(f"    Oracle: {m['oracleAddress']}   IRM: {m['irmAddress']}\n")
    return loan_asset_markets


if __name__ == "__main__":
    # Configure the quote asset (loan asset) here - options: USDC, WETH, EURC, etc.
    print(f"Fetching markets on Ethereum mainnet with {QUOTE_ASSET} as the loan asset...\n")
    markets = get_whitelisted_markets(loan_asset_symbol=QUOTE_ASSET)
    print(f"\nTotal {QUOTE_ASSET} loan markets returned: {len(markets)}")

