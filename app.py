
import streamlit as st
import json
import re
import uuid
from datetime import datetime, date
from pathlib import Path

from google import genai
from google.genai import types


# =====================================================
# 1. CONFIGURATION
# =====================================================

st.set_page_config(
    page_title="ReturnGuard AI 3.0",
    page_icon="📦",
    layout="wide"
)

DB_PATH = Path(__file__).parent / "orders.json"

RETURN_WINDOW = 7
GEMINI_MODEL = "gemini-3.5-flash-lite"


# =====================================================
# 2. GEMINI CLIENT
# =====================================================

def get_gemini_client():

    try:
        api_key = st.secrets.get("GEMINI_API_KEY", "")

        if not api_key:
            raise ValueError("Gemini API key is missing.")

        return genai.Client(api_key=api_key)

    except Exception as error:
        raise ValueError(
            f"Unable to initialize Gemini: {error}"
        )


def parse_json_response(response):

    if not response.text:
        raise ValueError("Gemini returned an empty response.")

    response_text = response.text.strip()

    response_text = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        response_text
    )

    result = json.loads(response_text)

    if not isinstance(result, dict):
        raise ValueError("Invalid Gemini response format.")

    return result


# =====================================================
# 3. ORDER DATABASE
# =====================================================

def load_orders():

    try:

        with open(DB_PATH, "r", encoding="utf-8") as file:

            data = json.load(file)

        orders = data.get("orders", [])

        if not isinstance(orders, list):
            raise ValueError("Orders must be a list.")

        return orders

    except Exception as error:

        st.error(f"Unable to load orders.json: {error}")

        return []


# =====================================================
# 4. NORMALIZE ORDER ID
# =====================================================

def normalize_order_id(value):

    if value is None:
        return ""

    match = re.search(
        r"\bRG\s*\d{4}\b",
        str(value).upper()
    )

    if not match:
        return ""

    return re.sub(
        r"\s+",
        "",
        match.group(0)
    )


def find_order(order_id, orders):

    normalized_id = normalize_order_id(order_id)

    if not normalized_id:
        return None

    for order in orders:

        database_id = normalize_order_id(
            order.get("order_id")
        )

        if database_id == normalized_id:
            return order

    return None


# =====================================================
# 5. GEMINI CUSTOMER MESSAGE EXTRACTION
# =====================================================

def extract_customer_details(client, message):

    prompt = f"""
You are an AI assistant for an ecommerce return management system.

Extract the following information from the customer's message.

CUSTOMER MESSAGE:
{message}

Return ONLY valid JSON:

{{
    "order_id": "",
    "item_name": "",
    "return_reason": "",
    "photo_notes": "",
    "resolution": "Replacement or Bank refund",
    "explicitly_used": false,
    "extraction_confidence": "high"
}}

Rules:

1. Extract the order ID exactly.
2. Never invent missing information.
3. Do not mark unused items as used.
4. Set explicitly_used to true only when the
   customer clearly states the product was used,
   worn, washed or consumed.
5. If resolution is not mentioned, choose Bank refund.
6. Do not invent photo observations.
7. Use low confidence if information is unclear.
8. Return valid JSON only.
"""

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        )
    )

    return parse_json_response(response)


# =====================================================
# 6. GEMINI IMAGE ANALYSIS
# =====================================================

def analyze_product_image(client, image_file):

    image_bytes = image_file.getvalue()

    image_part = types.Part.from_bytes(
        data=image_bytes,
        mime_type=image_file.type
    )

    prompt = """
You are assisting a D2C ecommerce return support team.

Analyze the uploaded product photograph.

Return ONLY valid JSON:

{
    "visible_condition": "no_obvious_damage",
    "observations": "",
    "confidence": "high",
    "human_review_required": false
}

Allowed visible_condition values:

- no_obvious_damage
- visible_damage
- possible_signs_of_use
- unclear

Rules:

1. Describe only what is visibly present.
2. Never claim that an item is unused merely
   because it looks new.
3. A photograph cannot prove previous use.
4. Do not invent hidden damage.
5. If image quality is poor, use unclear.
6. If evidence is uncertain, require human review.
7. Visible damage or possible signs of use require
   human verification.
8. Never make the final return decision from the
   photograph alone.
"""

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[
            prompt,
            image_part
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json"
        )
    )

    return parse_json_response(response)


# =====================================================
# 7. RETURN POLICY ENGINE
# =====================================================

def evaluate_return(
    order,
    reason,
    photo_notes,
    extracted_data,
    image_result
):

    # Protect against missing Gemini values

    reason = str(reason or "")
    photo_notes = str(photo_notes or "")

    if not isinstance(extracted_data, dict):
        extracted_data = {}

    if not isinstance(image_result, dict):
        image_result = None

    rejection_reasons = []
    review_reasons = []

    # Purchase date validation

    try:

        purchase_date = datetime.strptime(
            order["purchase_date"],
            "%Y-%m-%d"
        ).date()

        order_age = (
            date.today() - purchase_date
        ).days

    except Exception:

        order_age = None

        rejection_reasons.append(
            "Invalid or missing purchase date."
        )

    # Delivery status

    if str(order.get("status", "")).lower() != "delivered":

        rejection_reasons.append(
            "Order is not marked as delivered."
        )

    # Return window

    if order_age is not None:

        if order_age < 0:

            rejection_reasons.append(
                "Purchase date is in the future."
            )

        elif order_age > RETURN_WINDOW:

            rejection_reasons.append(
                f"Return window of {RETURN_WINDOW} days has expired."
            )

    # Category eligibility

    if order.get("returnable") is not True:

        rejection_reasons.append(
            f"Product category '{order.get('category', 'unknown')}' "
            "is non-returnable."
        )

    # Explicit used-item detection

    combined_text = (
        reason.lower() + " " + photo_notes.lower()
    )

    safe_phrases = [
        "unused",
        "not used",
        "never used",
        "unworn",
        "not worn",
        "not washed",
        "unwashed",
        "no signs of use"
    ]

    for phrase in safe_phrases:

        combined_text = combined_text.replace(
            phrase,
            ""
        )

    used_patterns = [
        r"\bused\b",
        r"\bworn\b",
        r"\bwashed\b",
        r"\bconsumed\b"
    ]

    explicitly_used = (
        extracted_data.get("explicitly_used") is True
    )

    if explicitly_used or any(
        re.search(pattern, combined_text)
        for pattern in used_patterns
    ):

        rejection_reasons.append(
            "Customer explicitly reports that the "
            "product was used, worn or washed."
        )

    # Missing reason

    if not reason.strip():

        review_reasons.append(
            "Return reason is missing."
        )

    # Extraction confidence

    confidence = str(
        extracted_data.get(
            "extraction_confidence"
        ) or "low"
    ).lower()

    if confidence != "high":

        review_reasons.append(
            "Customer information extraction requires verification."
        )

    # Image evidence

    if image_result is None:

        review_reasons.append(
            "Product photograph is missing or image analysis failed."
        )

    else:

        image_confidence = str(
            image_result.get("confidence") or "low"
        ).lower()

        image_condition = str(
            image_result.get("visible_condition") or "unclear"
        ).lower()

        if image_result.get(
            "human_review_required", True
        ) is not False:

            review_reasons.append(
                "Image assessment requires human verification."
            )

        if image_confidence != "high":

            review_reasons.append(
                "Image analysis confidence is insufficient."
            )

        if image_condition in [
            "visible_damage",
            "possible_signs_of_use",
            "unclear"
        ]:

            review_reasons.append(
                "Image shows possible condition concerns."
            )

    # Final decision

    if rejection_reasons:

        status = "Rejected"

    elif review_reasons:

        status = "Manual Review"

    else:

        status = "Approved"

    return {

        "status": status,

        "rejection_reasons": rejection_reasons,

        "review_reasons": review_reasons,

        "order_age": order_age

    }


# =====================================================
# 8. REVERSE PICKUP TICKET
# =====================================================

def generate_pickup_ticket(order, resolution):

    ticket = {

        "ticket_id": (
            "RP-" + uuid.uuid4().hex[:8].upper()
        ),

        "order_id": order["order_id"],

        "customer_name": order["customer_name"],

        "product": order["item_name"],

        "category": order["category"],

        "pickup_status": "Pickup requested - Demo",

        "pickup_address": (
            "Demo address - Verify before dispatch"
        ),

        "resolution": resolution,

        "created_at": datetime.now().isoformat()

    }

    # Replacement bonus credit

    if resolution == "Replacement":

        ticket["bonus_store_credit"] = round(
            float(order["price"]) * 0.05,
            2
        )

        ticket["voucher_code"] = (
            "REPLACE5-" + uuid.uuid4().hex[:6].upper()
        )

    else:

        ticket["bonus_store_credit"] = 0

        ticket["voucher_code"] = None

    return ticket


# =====================================================
# 9. CUSTOMER EMAIL
# =====================================================

def generate_customer_email(order, reasons, status):

    reason_text = "\n".join(
        ["- " + str(reason) for reason in reasons]
    )

    if status == "Manual Review":

        subject = "Your return request is under review"

        message = """
Our support team needs to verify some additional information.
No pickup has been scheduled yet.
"""

    else:

        subject = "Update on your return request"

        message = """
Unfortunately, your return request cannot be approved
under the current store return policy.
"""

    return f"""
Subject: {subject} - {order['order_id']}

Hello {order['customer_name']},

Thank you for contacting our customer support team.

We reviewed your request for {order['item_name']}.

{message}

Details:
{reason_text}

Please contact our support team if you need further assistance.

Regards,
Customer Support Team
"""


# =====================================================
# 10. APPLICATION HEADER
# =====================================================

st.title("📦 ReturnGuard AI 3.0")

st.subheader(
    "Gemini-Powered D2C Return Eligibility & Dispatch Agent"
)

st.write(
    "Automating customer return verification, "
    "image assessment and reverse pickup decisions."
)

st.info(
    "Demo environment: Uses mock order history. "
    "Pickup tickets and vouchers are simulated."
)


# =====================================================
# 11. SIDEBAR POLICY
# =====================================================

with st.sidebar:

    st.header("⚙️ Store Return Policy")

    st.write("📅 Return window: 7 days")

    st.write("🚫 Used items: Non-returnable")

    st.write("🚫 Personal care: Non-returnable")

    st.write("📷 Uncertain evidence: Human review")

    st.write("🎁 Replacement: 5% bonus credit")

    st.divider()

    st.caption("Powered by Google Gemini + Python")


# =====================================================
# 12. CUSTOMER INPUT
# =====================================================

orders = load_orders()

st.header("1. Customer Return Request")

customer_message = st.text_area(
    "Customer Message",

    placeholder=(
        "Example: I want to return order RG1001 "
        "because the Cotton T-Shirt is the wrong size."
    ),

    height=130
)

manual_order_id = st.text_input(
    "Order ID (optional override)",

    placeholder="RG1001"
)

resolution_override = st.selectbox(
    "Preferred Resolution",

    [
        "Use customer message",
        "Replacement",
        "Bank refund"
    ]
)

uploaded_image = st.file_uploader(
    "Upload product photograph",

    type=["jpg", "jpeg", "png"]
)

if uploaded_image:

    st.image(
        uploaded_image,

        caption="Customer product photograph",

        width=300
    )

st.caption(
    "Gemini analyzes product photographs. "
    "Visual assessments are supporting evidence, "
    "not proof of prior use."
)


# =====================================================
# 13. RUN AGENT
# =====================================================

if st.button(
    "🤖 Analyze Return with Gemini",

    type="primary",

    use_container_width=True
):

    st.session_state.pop("agent_result", None)

    if not customer_message.strip():

        st.error(
            "Please enter the customer return message."
        )

    elif not orders:

        st.error(
            "Order database is empty or unavailable."
        )

    else:

        try:

            client = get_gemini_client()

            # Customer message extraction

            with st.spinner(
                "Gemini is extracting customer information..."
            ):

                extracted = extract_customer_details(
                    client,
                    customer_message
                )

            # Order ID normalization

            raw_order_id = (
                manual_order_id
                if manual_order_id.strip()
                else extracted.get("order_id")
            )

            order_id = normalize_order_id(
                raw_order_id
            )

            if not order_id:

                st.error(
                    "Order ID could not be identified. "
                    "Please enter a valid ID such as RG1001."
                )

                st.stop()

            # Find order

            order = find_order(
                order_id,
                orders
            )

            if not order:

                st.error(
                    f"Order {order_id} was not found. "
                    "No pickup ticket generated."
                )

                st.stop()

            # Database is the source of truth

            extracted["item_name"] = order["item_name"]

            # Determine resolution

            if resolution_override == "Use customer message":

                resolution = str(
                    extracted.get("resolution")
                    or "Bank refund"
                ).strip()

            else:

                resolution = resolution_override

            if resolution not in [
                "Replacement",
                "Bank refund"
            ]:

                resolution = "Bank refund"

            # Safe Gemini fields

            reason = str(
                extracted.get("return_reason") or ""
            )

            photo_notes = str(
                extracted.get("photo_notes") or ""
            )

            # Image analysis

            image_result = None

            image_error = None

            if uploaded_image:

                with st.spinner(
                    "Gemini is analyzing the product photograph..."
                ):

                    try:

                        image_result = analyze_product_image(
                            client,
                            uploaded_image
                        )

                    except Exception as error:

                        image_error = str(error)

            # Independent policy engine

            decision = evaluate_return(
                order,
                reason,
                photo_notes,
                extracted,
                image_result
            )

            # Store result

            st.session_state["agent_result"] = {

                "order": order,

                "extracted": extracted,

                "decision": decision,

                "image_result": image_result,

                "image_error": image_error,

                "resolution": resolution

            }

        except Exception as error:

            st.error(
                "Gemini processing failed. "
                "No automatic approval was issued."
            )

            st.code(str(error))


# =====================================================
# 14. DISPLAY RESULTS
# =====================================================

if "agent_result" in st.session_state:

    result = st.session_state["agent_result"]

    order = result["order"]

    extracted = result["extracted"]

    decision = result["decision"]

    image_result = result["image_result"]

    st.divider()

    # Extracted information

    st.header("2. Extracted Customer Information")

    st.json({

        "order_id": order["order_id"],

        "item_name": order["item_name"],

        "return_reason": extracted.get("return_reason"),

        "photo_notes": extracted.get("photo_notes"),

        "resolution": result["resolution"],

        "extraction_confidence": extracted.get(
            "extraction_confidence"
        )

    })

    # Order information

    st.subheader("Verified Order Details")

    col1, col2, col3 = st.columns(3)

    with col1:

        st.metric(
            "Order ID",
            order["order_id"]
        )

    with col2:

        st.metric(
            "Product",
            order["item_name"]
        )

    with col3:

        age = decision["order_age"]

        st.metric(
            "Order Age",
            f"{age} days" if age is not None else "Unknown"
        )

    # Image analysis

    st.header("3. Product Image Assessment")

    if image_result:

        st.json(image_result)

    elif result["image_error"]:

        st.warning(
            "Image analysis failed: "
            + result["image_error"]
        )

    else:

        st.warning(
            "No product photograph was supplied."
        )

    st.divider()

    # Decision

    st.header("4. Agent Decision")

    status = decision["status"]

    if status == "Approved":

        st.success("✅ RETURN APPROVED")

        st.write(
            "All predefined return-policy checks passed."
        )

        ticket = generate_pickup_ticket(
            order,
            result["resolution"]
        )

        st.subheader(
            "🚚 Reverse Pickup Dispatch Ticket"
        )

        st.json(ticket)

        st.download_button(

            "⬇️ Download Pickup Ticket",

            data=json.dumps(
                ticket,
                indent=4
            ),

            file_name=f"{ticket['ticket_id']}.json",

            mime="application/json"

        )

        if ticket["voucher_code"]:

            st.success(
                "🎁 Replacement bonus credit: "
                f"₹{ticket['bonus_store_credit']:.2f}"
            )

            st.write("Your demo voucher code:")

            st.code(ticket["voucher_code"])

        else:

            st.info(
                "Bank refund selected. "
                "No replacement voucher generated."
            )

    elif status == "Rejected":

        st.error("❌ RETURN REJECTED")

        st.write("Policy violations:")

        for reason in decision["rejection_reasons"]:

            st.write("• " + reason)

    else:

        st.warning("⚠️ MANUAL REVIEW REQUIRED")

        st.write("The following checks need attention:")

        for reason in decision["review_reasons"]:

            st.write("• " + reason)

    # Email generation

    if status != "Approved":

        all_reasons = (
            decision["rejection_reasons"]
            + decision["review_reasons"]
        )

        email = generate_customer_email(
            order,
            all_reasons,
            status
        )

        st.subheader("📧 Customer Explanation Email")

        st.code(
            email,
            language="text"
        )

        st.download_button(

            "⬇️ Download Customer Email",

            data=email,

            file_name=(
                f"Return_Update_{order['order_id']}.txt"
            ),

            mime="text/plain"

        )

        st.info(
            "No pickup ticket has been generated."
        )

    st.caption(
        "Demo tickets and vouchers are simulated. "
        "Manual verification is required for uncertain cases."
    )


# =====================================================
# 15. MOCK ORDER HISTORY
# =====================================================

st.divider()

st.header("5. Mock Order History")

if orders:

    st.dataframe(
        orders,

        use_container_width=True,

        hide_index=True
    )

else:

    st.warning(
        "No order records available."
    )


# =====================================================
# 16. FOOTER
# =====================================================

st.divider()

st.caption(
    "ReturnGuard AI 3.0 | "
    "Gemini + Python + Streamlit | "
    "D2C Return Automation"
)
