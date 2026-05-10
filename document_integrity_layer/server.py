"""Web dashboard server for premium features."""

import os
from pathlib import Path
from datetime import datetime
from typing import List

from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import stripe
from dotenv import load_dotenv

from .models import Violation, SeverityLevel, ViolationType

load_dotenv()

# Stripe configuration
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
STRIPE_PUBLISHABLE_KEY = os.getenv("STRIPE_PUBLISHABLE_KEY")
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-in-production")

if SECRET_KEY == "change-this-in-production":
    raise RuntimeError("SECRET_KEY must be changed from default value")

# Database setup
Base = declarative_base()
engine = create_engine("sqlite:///dil.db")
SessionLocal = sessionmaker(bind=engine)


class ScanRecord(Base):
    """Database model for scan history."""
    __tablename__ = "scans"

    id = Column(Integer, primary_key=True)
    commit_hash = Column(String(40), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    file_path = Column(String(500))
    violation_type = Column(String(50))
    severity = Column(String(20))
    message = Column(Text)
    details = Column(Text, nullable=True)


Base.metadata.create_all(engine)

# FastAPI app
app = FastAPI(title="Document Integrity Layer Dashboard")

# Templates
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main dashboard showing recent scans."""
    db = SessionLocal()
    recent_scans = db.query(ScanRecord).order_by(ScanRecord.timestamp.desc()).limit(100).all()
    db.close()

    # Group by file
    by_file = {}
    for scan in recent_scans:
        by_file.setdefault(scan.file_path, []).append(scan)

    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "scans_by_file": by_file,
        "total_violations": len(recent_scans),
    })


@app.get("/pricing", response_class=HTMLResponse)
async def pricing(request: Request):
    """Pricing page."""
    return templates.TemplateResponse("pricing.html", {
        "request": request,
        "stripe_publishable_key": STRIPE_PUBLISHABLE_KEY,
    })


@app.post("/create-checkout-session")
async def create_checkout_session():
    """Create Stripe checkout session."""
    try:
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[
                {
                    "price_data": {
                        "currency": "usd",
                        "product_data": {
                            "name": "Document Integrity Layer Premium",
                            "description": "Web dashboard, corruption history, webhook alerts, PDF reports",
                        },
                        "unit_amount": 1900,  # $19.00
                        "recurring": {"interval": "month"},
                    },
                    "quantity": 1,
                }
            ],
            mode="subscription",
            success_url=request.url_for("success") + "?session_id={CHECKOUT_SESSION_ID}",
            cancel_url=request.url_for("pricing"),
        )
        return {"sessionId": checkout_session.id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/success", response_class=HTMLResponse)
async def success(request: Request, session_id: str):
    """Payment success page."""
    return templates.TemplateResponse("success.html", {
        "request": request,
        "session_id": session_id,
    })


@app.post("/webhook")
async def stripe_webhook(request: Request):
    """Handle Stripe webhook events."""
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, os.getenv("STRIPE_WEBHOOK_SECRET")
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid signature")

    # Handle subscription events
    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        # Here you would activate premium features for the customer
        # Store customer ID, subscription ID, etc.
        pass

    return {"status": "success"}


@app.get("/history", response_class=HTMLResponse)
async def history(request: Request):
    """Violation history with filters."""
    db = SessionLocal()
    scans = db.query(ScanRecord).order_by(ScanRecord.timestamp.desc()).all()
    db.close()

    return templates.TemplateResponse("history.html", {
        "request": request,
        "scans": scans,
    })


@app.get("/api/scans")
async def api_scans():
    """API endpoint for scan data (for CLI integration)."""
    db = SessionLocal()
    scans = db.query(ScanRecord).order_by(ScanRecord.timestamp.desc()).limit(50).all()
    db.close()

    return {
        "scans": [
            {
                "id": scan.id,
                "timestamp": scan.timestamp.isoformat(),
                "file_path": scan.file_path,
                "violation_type": scan.violation_type,
                "severity": scan.severity,
                "message": scan.message,
            }
            for scan in scans
        ]
    }


def run():
    """Run the dashboard server."""
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    run()
