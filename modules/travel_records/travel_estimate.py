from modules.travel_records.schema import TravelRecordPreviewRequest, TravelRecordPreviewResponse


def estimate_travel(request: TravelRecordPreviewRequest) -> TravelRecordPreviewResponse:
    """里程／碳排試算(§7.1 步驟 1.3)。

    TDX／Maps／排放係數查找尚未串接(見 §7.3／§7.4),故暫時一律回傳
    degraded=True + 空值,讓 App 端可先對接 preview 端點的 I/O 契約,
    不被計算引擎進度卡住。待 7.4 完成後,此函式改為真實查找與計算。
    """
    return TravelRecordPreviewResponse(distance_km=None, co2e_kg=None, factor_id=None, degraded=True)
