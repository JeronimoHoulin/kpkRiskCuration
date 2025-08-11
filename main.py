import time, logging, requests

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

# Whitelisted markets, Ethereum only (chainId 1)
WHITELISTED_ETH_MARKETS = """
query ($first:Int!, $skip:Int!) {
  markets(
    first: $first
    skip: $skip
    where: { whitelisted: true, chainId_in: [1] }
  ) {
    pageInfo { count countTotal }
    items {
      uniqueKey
      lltv
      oracleAddress
      irmAddress
      loanAsset { address symbol decimals }
      collateralAsset { address symbol decimals }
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

COLLATERAL_ALLOWLIST = {
    "WETH", "WBTC", "cbBTC", "wstETH", "weETH",  # high weight
    "rETH", "osETH", "ETHx", "sUSDS"           # low weight
}

def fetch_all_whitelisted_eth():
    first, skip, out = 100, 0, []
    while True:
        data = gql(WHITELISTED_ETH_MARKETS, {"first": first, "skip": skip})
        page = data["markets"]
        out.extend(page["items"])
        skip += page["pageInfo"]["count"]
        if skip >= page["pageInfo"]["countTotal"]:
            break
    return out

def filter_usdc_loan_and_my_collateral(markets):
    keep = []
    for m in markets:
        # Check if loanAsset and collateralAsset exist and are not None
        if not m.get("loanAsset") or not m.get("collateralAsset"):
            continue
        
        loan_sym = m["loanAsset"]["symbol"]
        coll_sym = m["collateralAsset"]["symbol"]
        
        if loan_sym == "USDC" and coll_sym in COLLATERAL_ALLOWLIST:
            keep.append(m)
    return keep

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    all_wl_eth = fetch_all_whitelisted_eth()
    print(f"Total whitelisted ETH markets fetched: {len(all_wl_eth)}")
    
    # Debug: Show all USDC loan markets
    usdc_markets = []
    for m in all_wl_eth:
        if m.get("loanAsset") and m["loanAsset"]["symbol"] == "USDC":
            usdc_markets.append(m)
    print(f"Total USDC loan markets: {len(usdc_markets)}")
    
    mine = filter_usdc_loan_and_my_collateral(all_wl_eth)
    
    # Deduplicate by uniqueKey to avoid duplicates
    seen_keys = set()
    unique_markets = []
    for m in mine:
        if m['uniqueKey'] not in seen_keys:
            seen_keys.add(m['uniqueKey'])
            unique_markets.append(m)
    
    print(f"Found {len(unique_markets)} unique whitelisted USDC-loan markets on Ethereum for your collateral set:\n")
    
    for m in unique_markets:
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
