from Whitelisted_Markets import get_whitelisted_markets, gql


USER_MARKET_POSITIONS = """
query ($user:String!, $marketKey:String!) {
  marketPositions(
    where: {
      user: { address: $user }
      market: { uniqueKey: $marketKey }
    }
  ) {
    items {
      state {
        supplyAssets
        borrowAssets
      }
    }
  }
}
"""


VAULT_POSITIONS = """
query ($first:Int!, $vaults:[String!]!) {
  vaultPositions(
    first: $first
    orderBy: Shares
    orderDirection: Desc
    where: { vaultAddress_in: $vaults }
  ) {
    items {
      vault { address }
      state { shares assets assetsUsd }
    }
  }
}
"""

ALL_ETH_VAULTS = """
query ($first:Int!, $skip:Int!) {
  vaults(
    first: $first
    skip: $skip
    where: { chainId_in: [1] }
  ) {
    pageInfo { count countTotal }
    items { address }
  }
}
"""


def get_user_positions_for_markets(user_address: str):
    """Return a list of dicts with per-market user balances for all whitelisted markets.

    Each item contains: uniqueKey, collateralSymbol, loanSymbol, supplyAssets, borrowAssets.
    """
    markets = get_whitelisted_markets()
    results = []
    for m in markets:
        unique_key = m.get("uniqueKey")
        if not unique_key:
            continue
        try:
            data = gql(
                USER_MARKET_POSITIONS,
                {"user": user_address, "marketKey": unique_key},
            )
        except Exception:
            # Skip markets that error for any reason
            continue

        items = (data or {}).get("marketPositions", {}).get("items", [])
        if not items:
            continue
        state = items[0].get("state", {})
        supply_assets = state.get("supplyAssets") or "0"
        borrow_assets = state.get("borrowAssets") or "0"

        results.append(
            {
                "uniqueKey": unique_key,
                "collateral": m.get("collateralAsset", {}).get("symbol"),
                "loan": m.get("loanAsset", {}).get("symbol"),
                "supplyAssets": supply_assets,
                "borrowAssets": borrow_assets,
            }
        )
    return results


def get_vault_positions(vault_addresses: list[str], first: int = 100):
    """Return positions held by users in the provided vault addresses.

    Returns a list with items: vaultAddress, shares, assets, assetsUsd.
    """
    try:
        data = gql(VAULT_POSITIONS, {"first": first, "vaults": vault_addresses})
    except Exception:
        return []
    items = (data or {}).get("vaultPositions", {}).get("items", [])
    out = []
    for it in items:
        out.append(
            {
                "vaultAddress": (it.get("vault") or {}).get("address"),
                "shares": (it.get("state") or {}).get("shares"),
                "assets": (it.get("state") or {}).get("assets"),
                "assetsUsd": (it.get("state") or {}).get("assetsUsd"),
            }
        )
    return out


def fetch_all_eth_vault_addresses() -> list[str]:
    first, skip, out = 100, 0, []
    while True:
        data = gql(ALL_ETH_VAULTS, {"first": first, "skip": skip})
        page = (data or {}).get("vaults", {})
        items = page.get("items", [])
        out.extend([it.get("address") for it in items if it.get("address")])
        count = page.get("pageInfo", {}).get("count", 0)
        total = page.get("pageInfo", {}).get("countTotal", 0)
        skip += count
        if skip >= total or count == 0:
            break
    return out


def chunked(seq: list[str], size: int) -> list[list[str]]:
    return [seq[i:i + size] for i in range(0, len(seq), size)]


def get_all_eth_vault_positions(batch_size: int = 50, first_per_query: int = 100):
    """Fetch vault positions across all Ethereum vaults.

    Returns list of dicts: vaultAddress, shares, assets, assetsUsd.
    """
    vaults = fetch_all_eth_vault_addresses()
    results: list[dict] = []
    for batch in chunked(vaults, batch_size):
        positions = get_vault_positions(batch, first=first_per_query)
        results.extend(positions)
    return results


if __name__ == "__main__":
    # Fetch vault positions for a single specified vault only
    target_vault = "0xBEEF01735c132Ada46AA9aA4c54623cAA92A64CB"
    positions = get_vault_positions([target_vault], first=100)
    for vp in positions:
        print(
            f"vault={vp['vaultAddress']} | shares={vp['shares']} | assets={vp['assets']} | assetsUsd={vp['assetsUsd']}"
        )