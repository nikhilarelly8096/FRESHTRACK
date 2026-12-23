
import os
import logging

from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

from services.market_api_service import synchronize_market_prices


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger("FreshTrackScheduler")

SYNC_INTERVAL_HOURS = int(
    os.getenv("MARKET_SYNC_INTERVAL_HOURS", "6")
)

scheduler = BackgroundScheduler(
    timezone="Asia/Kolkata"
)

_scheduler_started = False


# --------------------------------------------------
# MARKET PRICE SYNC JOB
# --------------------------------------------------

def market_price_sync_job():
    """
    Automatically synchronize mandi market prices.
    """

    logger.info("Starting scheduled market price synchronization.")

    try:
        result = synchronize_market_prices()

        if result.get("success"):
            logger.info(
                "Market synchronization successful. "
                "Received: %s | Saved: %s | Skipped: %s",
                result.get("records_received"),
                result.get("records_saved"),
                result.get("records_skipped")
            )

        else:
            logger.error(
                "Market synchronization failed: %s",
                result.get("message")
            )

        return result

    except Exception:
        logger.exception("Unexpected scheduler job error.")


# --------------------------------------------------
# START SCHEDULER
# --------------------------------------------------

def start_scheduler():
    """
    Start the background scheduler once.

    Call this from your Flask application startup.
    """

    global _scheduler_started

    if _scheduler_started or scheduler.running:
        logger.info("FreshTrack scheduler is already running.")
        return

    if SYNC_INTERVAL_HOURS < 1:
        raise ValueError(
            "MARKET_SYNC_INTERVAL_HOURS must be at least 1."
        )

    scheduler.add_job(
        func=market_price_sync_job,
        trigger=IntervalTrigger(
            hours=SYNC_INTERVAL_HOURS,
            timezone="Asia/Kolkata"
        ),
        id="freshtrack_market_price_sync",
        name="FreshTrack Mandi Price Synchronization",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        next_run_time=datetime.now()
    )

    scheduler.start()

    _scheduler_started = True

    logger.info(
        "FreshTrack scheduler started. "
        "Market synchronization interval: %s hours.",
        SYNC_INTERVAL_HOURS
    )


# --------------------------------------------------
# STOP SCHEDULER
# --------------------------------------------------

def stop_scheduler():
    """
    Stop the background scheduler safely.
    """

    global _scheduler_started

    if scheduler.running:
        scheduler.shutdown(wait=False)

    _scheduler_started = False

    logger.info("FreshTrack scheduler stopped.")


# --------------------------------------------------
# MANUAL SYNC
# --------------------------------------------------

def run_market_sync_now():
    """
    Manually trigger market price synchronization.
    """

    logger.info("Manual market synchronization requested.")

    return market_price_sync_job()


# --------------------------------------------------
# SCHEDULER STATUS
# --------------------------------------------------

def get_scheduler_status():
    """
    Return scheduler status for the admin dashboard.
    """

    jobs = []

    if scheduler.running:

        for job in scheduler.get_jobs():

            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run_time": (
                    job.next_run_time.isoformat()
                    if job.next_run_time
                    else None
                )
            })

    return {
        "running": scheduler.running,
        "interval_hours": SYNC_INTERVAL_HOURS,
        "jobs": jobs
    }


# --------------------------------------------------
# DIRECT TEST
# --------------------------------------------------

if __name__ == "__main__":

    print("Starting FreshTrack scheduler...")

    start_scheduler()

    try:
        print("Scheduler is running.")
        print("Press CTRL+C to stop.")

        while True:
            import time
            time.sleep(1)

    except KeyboardInterrupt:
        stop_scheduler()
        print("Scheduler stopped.")
