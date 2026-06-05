import asyncio
import json
from django.shortcuts import render
from django.http import StreamingHttpResponse
from marketdata.services.feed_queue import get_feed_queue
from asgiref.sync import async_to_sync
from django.views.decorators.http import require_POST
from django.http import JsonResponse, HttpResponseBadRequest
from django.views.decorators.csrf import csrf_exempt
from marketdata.services.command_queue import get_command_queue
from marketdata.services.subscription import build_subscription_payload
from marketdata.services.feed_queue import get_feed_queue

def market_data_view(request):
    return render(request, "market_data.html")


# def market_data_stream(request):
#     q = get_feed_queue()

#     def event_stream():
#         while True:
#             try:
#                 # Get from async queue in a sync way
#                 item = async_to_sync(q.get)()
#                 yield f"data: {json.dumps(item)}\n\n"
#             except GeneratorExit:
#                 break
#             except Exception as e:
#                 yield f": error {str(e)}\n\n"

#     return StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    

def market_data_stream(request):
    q = get_feed_queue()

    def event_stream():
        while True:
            try:
                item = q.get() 
                yield f"data: {json.dumps(item)}\n\n"
            except GeneratorExit:
                break
            except Exception as e:
                yield f": error {str(e)}\n\n"

    return StreamingHttpResponse(event_stream(), content_type="text/event-stream")


@csrf_exempt
@require_POST
def api_subscribe(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        instrument_keys = data.get("instrumentKeys", [])
        mode = data.get("mode", "full")

        if not instrument_keys:
            return HttpResponseBadRequest("instrumentKeys is required")

        payload_bytes = build_subscription_payload(
            instrument_keys=instrument_keys,
            mode=mode
        )

        q = get_command_queue()

        # SAFE VERSION FOR DJANGO
        asyncio.run(q.put(payload_bytes))

        return JsonResponse({"status": "ok", "queued": True})

    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)





@csrf_exempt
@require_POST
def api_unsubscribe(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        instrument_keys = data.get("instrumentKeys", [])

        if not instrument_keys:
            return HttpResponseBadRequest("instrumentKeys is required")

        import uuid
        unsub_payload = {
            "guid": uuid.uuid4().hex[:20],
            "method": "unsub",
            "data": {"instrumentKeys": instrument_keys}
        }

        payload_bytes = json.dumps(unsub_payload).encode("utf-8")
        q = get_command_queue()

        # SAFE VERSION
        asyncio.run(q.put(payload_bytes))

        return JsonResponse({"status": "ok", "queued": True})

    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)



@csrf_exempt
@require_POST
def api_change_mode(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
        instrument_keys = data.get("instrumentKeys", [])
        new_mode = data.get("mode")

        if not instrument_keys or not new_mode:
            return HttpResponseBadRequest("instrumentKeys and mode are required")

        import uuid
        change_payload = {
            "guid": uuid.uuid4().hex[:20],
            "method": "change_mode",
            "data": {
                "instrumentKeys": instrument_keys,
                "mode": new_mode
            }
        }

        payload_bytes = json.dumps(change_payload).encode("utf-8")
        q = get_command_queue()

        # SAFE VERSION
        asyncio.run(q.put(payload_bytes))

        return JsonResponse({"status": "ok", "queued": True})

    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)
