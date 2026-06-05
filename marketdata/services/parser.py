# marketdata/services/parser.py
import marketdata.protobuf.MarketDataFeedV3_pb2 as pb
import traceback

class MarketDataParser:
    def parse_binary_message(self, binary_message):
        """
        Parse a binary protobuf FeedResponse (as defined in your proto).
        Returns a plain dict with extracted fields or None on failure.
        """
        try:
            fr = pb.FeedResponse()
            fr.ParseFromString(binary_message)
            return self._extract_feed_response(fr)
        except Exception as e:
            print("Protobuf parse error:", e)
            traceback.print_exc()
            return None

    def _extract_feed_response(self, fr: pb.FeedResponse):
        out = {
            "type": int(fr.type) if fr is not None else None,
            "currentTs": str(fr.currentTs) if fr.currentTs else None,
            "feeds": {},
            "marketInfo": {}
        }

        # marketInfo map<string, MarketStatus>
        try:
            if fr.marketInfo and fr.marketInfo.segmentStatus:
                out["marketInfo"]["segmentStatus"] = {k: int(v) for k, v in fr.marketInfo.segmentStatus.items()}
        except Exception:
            pass

        # feeds is map<string, Feed>
        for instrument_key, feed in fr.feeds.items():
            feed_obj = {"requestMode": int(feed.requestMode) if hasattr(feed, "requestMode") else None}

            # LTPC
            if feed.HasField("ltpc"):
                lt = feed.ltpc
                feed_obj["ltpc"] = _safe_ltpc_to_dict(lt)

            # FullFeed -> check fullFeed presence
            if feed.HasField("fullFeed"):
                ff = feed.fullFeed
                # marketFF present?
                try:
                    if ff.HasField("marketFF"):
                        mff = ff.marketFF
                        feed_obj.setdefault("full", {}) 
                        feed_obj["full"]["ltpc"] = _safe_ltpc_to_dict(mff.ltpc) if mff.HasField("ltpc") else None
                        feed_obj["full"]["marketLevel"] = _market_level_to_list(mff.marketLevel) if hasattr(mff, "marketLevel") else None
                        feed_obj["full"]["optionGreeks"] = _option_greeks_to_dict(mff.optionGreeks) if mff.HasField("optionGreeks") else None
                        feed_obj["full"]["marketOHLC"] = _market_ohlc_to_list(mff.marketOHLC) if mff.HasField("marketOHLC") else None
                        feed_obj["full"]["atp"] = getattr(mff, "atp", None)
                        feed_obj["full"]["vtt"] = str(getattr(mff, "vtt", None)) if getattr(mff, "vtt", None) else None
                        feed_obj["full"]["oi"] = getattr(mff, "oi", None)
                        feed_obj["full"]["iv"] = getattr(mff, "iv", None)
                        feed_obj["full"]["tbq"] = getattr(mff, "tbq", None)
                        feed_obj["full"]["tsq"] = getattr(mff, "tsq", None)
                except Exception:
                    pass

                # indexFF present?
                try:
                    if ff.HasField("indexFF"):
                        iff = ff.indexFF
                        feed_obj.setdefault("index_full", {})
                        feed_obj["index_full"]["ltpc"] = _safe_ltpc_to_dict(iff.ltpc) if iff.HasField("ltpc") else None
                        feed_obj["index_full"]["marketOHLC"] = _market_ohlc_to_list(iff.marketOHLC) if iff.HasField("marketOHLC") else None
                except Exception:
                    pass

            # FirstLevelWithGreeks
            if feed.HasField("firstLevelWithGreeks"):
                fl = feed.firstLevelWithGreeks
                feed_obj["firstLevelWithGreeks"] = {
                    "ltpc": _safe_ltpc_to_dict(fl.ltpc) if fl.HasField("ltpc") else None,
                    "firstDepth": _quote_to_dict(fl.firstDepth) if hasattr(fl, "firstDepth") and fl.firstDepth is not None else None,
                    "optionGreeks": _option_greeks_to_dict(fl.optionGreeks) if fl.HasField("optionGreeks") else None,
                    "vtt": str(getattr(fl, "vtt", None)) if getattr(fl, "vtt", None) else None,
                    "oi": getattr(fl, "oi", None),
                    "iv": getattr(fl, "iv", None)
                }

            out["feeds"][instrument_key] = feed_obj

        return out

# helper functions
def _safe_ltpc_to_dict(lt):
    return {
        "ltp": lt.ltp if hasattr(lt, "ltp") else None,
        "ltt": str(lt.ltt) if getattr(lt, "ltt", None) else None,
        "ltq": str(lt.ltq) if getattr(lt, "ltq", None) else None,
        "cp": lt.cp if hasattr(lt, "cp") else None
    }

def _quote_to_dict(q):
    if q is None:
        return None
    return {
        "bidQ": str(getattr(q, "bidQ", None)) if getattr(q, "bidQ", None) is not None else None,
        "bidP": getattr(q, "bidP", None),
        "askQ": str(getattr(q, "askQ", None)) if getattr(q, "askQ", None) is not None else None,
        "askP": getattr(q, "askP", None)
    }

def _option_greeks_to_dict(g):
    if g is None:
        return None
    return {
        "delta": getattr(g, "delta", None),
        "theta": getattr(g, "theta", None),
        "gamma": getattr(g, "gamma", None),
        "vega": getattr(g, "vega", None),
        "rho": getattr(g, "rho", None)
    }

def _market_level_to_list(market_level):
    out = []
    try:
        if market_level is None:
            return out
        for q in getattr(market_level, "bidAskQuote", []):
            out.append(_quote_to_dict(q))
    except Exception:
        pass
    return out

def _market_ohlc_to_list(marketOHLC):
    out = []
    try:
        if marketOHLC is None:
            return out
        for o in getattr(marketOHLC, "ohlc", []):
            out.append({
                "interval": getattr(o, "interval", None),
                "open": getattr(o, "open", None),
                "high": getattr(o, "high", None),
                "low": getattr(o, "low", None),
                "close": getattr(o, "close", None),
                "vol": str(getattr(o, "vol", None)) if getattr(o, "vol", None) is not None else None,
                "ts": str(getattr(o, "ts", None)) if getattr(o, "ts", None) is not None else None
            })
    except Exception:
        pass
    return out
