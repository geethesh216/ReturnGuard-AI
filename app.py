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
# 10. AESTHETIC USER INTERFACE
# =====================================================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');

:root {
    --rg-ink: #292631;
    --rg-muted: #77727D;
    --rg-rose: #B86F83;
    --rg-rose-dark: #96566A;
    --rg-blush: #F7EDEF;
    --rg-blush-2: #FCF6F6;
    --rg-line: #EEE4E6;
    --rg-card: #FFFFFF;
}

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
}

.stApp {
    background: #FBF9F8;
    color: var(--rg-ink);
}

.block-container {
    max-width: 1180px;
    padding-top: 2rem;
    padding-bottom: 3rem;
}

h1, h2, h3 {
    font-family: 'Manrope', sans-serif !important;
    color: var(--rg-ink);
}

[data-testid="stSidebar"] {
    background: #F6EFF0;
    border-right: 1px solid var(--rg-line);
}

[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3 {
    color: var(--rg-ink);
}

div[data-testid="stMetric"] {
    background: white;
    border: 1px solid var(--rg-line);
    padding: 16px;
    border-radius: 15px;
}

div[data-testid="stMetricLabel"] {
    color: var(--rg-muted);
}

div[data-testid="stMetricValue"] {
    color: var(--rg-ink);
}

.stButton > button,
.stDownloadButton > button {
    border-radius: 11px;
    border: 1px solid #D9B8C1;
    background: var(--rg-rose);
    color: white;
    font-weight: 600;
    min-height: 2.7rem;
}

.stButton > button:hover,
.stDownloadButton > button:hover {
    background: var(--rg-rose-dark);
    color: white;
    border-color: var(--rg-rose-dark);
}

.stTextInput input,
.stTextArea textarea,
[data-baseweb="select"] > div {
    border-radius: 10px !important;
    border-color: #E8DADD !important;
    background: #FFFFFF !important;
}

[data-testid="stFileUploader"] {
    background: white;
    border: 1px dashed #D9B8C1;
    border-radius: 14px;
    padding: 12px;
}

.rg-hero {
    background: linear-gradient(
        115deg,
        #F5E8EB 0%,
        #FCF7F6 60%,
        #F2E9EC 100%
    );
    border: 1px solid #EEDDE1;
    border-radius: 22px;
    padding: 27px 30px;
    margin-bottom: 24px;
}

.rg-brand {
    color: #8E596A;
    letter-spacing: 2px;
    font-size: 11px;
    font-weight: 700;
}

.rg-hero-title {
    font-family: 'Manrope', sans-serif;
    font-size: 32px;
    font-weight: 800;
    color: #302A32;
    margin: 7px 0 4px;
}

.rg-subtitle {
    color: #756C74;
    font-size: 14px;
}

.rg-card {
    background: white;
    border: 1px solid var(--rg-line);
    border-radius: 17px;
    padding: 19px 20px;
    margin: 9px 0 15px;
    box-shadow: 0 3px 14px rgba(68, 42, 52, .035);
}

.rg-card-title {
    font-family: 'Manrope', sans-serif;
    font-weight: 700;
    font-size: 16px;
    color: #39313A;
    margin-bottom: 10px;
}

.rg-label {
    color: #8B8188;
    font-size: 11px;
    letter-spacing: .7px;
    text-transform: uppercase;
    font-weight: 700;
}

.rg-value {
    color: #302A32;
    font-size: 15px;
    font-weight: 600;
    margin-top: 4px;
    overflow-wrap: anywhere;
}

.rg-muted {
    color: var(--rg-muted);
    font-size: 13px;
    line-height: 1.55;
}

.rg-status {
    border-radius: 15px;
    padding: 18px 20px;
    margin: 12px 0 18px;
}

.rg-approved {
    background: #EDF5EF;
    border: 1px solid #D5E8D9;
    color: #326344;
}

.rg-rejected {
    background: #F9EEEE;
    border: 1px solid #EED7D7;
    color: #914D52;
}

.rg-review {
    background: #F8F2E8;
    border: 1px solid #EDE1C9;
    color: #826332;
}

.rg-status-title {
    font-family: 'Manrope', sans-serif;
    font-weight: 800;
    font-size: 19px;
    margin-bottom: 4px;
}

.rg-pill {
    display: inline-block;
    padding: 5px 10px;
    border-radius: 20px;
    background: #F5E9EC;
    color: #925D6D;
    font-size: 11px;
    font-weight: 700;
}

.rg-divider {
    height: 1px;
    background: #F0E7E9;
    margin: 14px 0;
}

[data-testid="stAlert"] {
    border-radius: 12px;
}

footer {
    visibility: hidden;
}
</style>
""", unsafe_allow_html=True)


# =====================================================
# 11. SIDEBAR
# =====================================================

with st.sidebar:

    st.markdown(
        "<div class='rg-brand'>RETURNGUARD AI</div>",
        unsafe_allow_html=True
    )

    st.markdown("## Return policy")

    st.markdown("**7 days** · Return window")
    st.markdown("**Used items** · Non-returnable")
    st.markdown("**Personal care** · Non-returnable")
    st.markdown("**Uncertain evidence** · Human review")
    st.markdown("**Replacement** · 5% bonus credit")

    st.divider()

    st.caption("Powered by Gemini · Demo environment")


# =====================================================
# 12. MAIN HEADER
# =====================================================

st.markdown("""
<div class="rg-hero">
    <div class="rg-brand">RETURNS INTELLIGENCE STUDIO</div>
    <div class="rg-hero-title">Returns, made simpler.</div>
    <div class="rg-subtitle">
        AI-powered return verification and dispatch management
        for D2C support teams.
    </div>
</div>
""", unsafe_allow_html=True)


# =====================================================
# 13. LOAD ORDERS
# =====================================================

orders = load_orders()


# =====================================================
# 14. CUSTOMER REQUEST FORM
# =====================================================

st.markdown(
    "<div class='rg-card-title'>01 · Customer return request</div>",
    unsafe_allow_html=True
)

left, right = st.columns([1.45, 1], gap="large")


with left:

    customer_message = st.text_area(
        "Customer message",
        placeholder=(
            "Example: I want to return order RG1001 because "
            "the Cotton T-Shirt is the wrong size. It is unused "
            "and the tags are attached."
        ),
        height=145,
        label_visibility="visible"
    )

    manual_order_id = st.text_input(
        "Order ID (optional override)",
        placeholder="RG1001"
    )


with right:

    resolution_override = st.selectbox(
        "Preferred resolution",
        [
            "Use customer message",
            "Replacement",
            "Bank refund"
        ]
    )

    uploaded_image = st.file_uploader(
        "Product photograph",
        type=["jpg", "jpeg", "png"],
        help="Upload a clear photo of the returned item."
    )

    if uploaded_image:

        st.image(
            uploaded_image,
            caption="Uploaded product photograph",
            use_container_width=True
        )


st.caption(
    "Photo assessment is supporting evidence only; "
    "a photograph cannot prove that an item was never used."
)


run_agent = st.button(
    "✦  Analyze return request",
    type="primary",
    use_container_width=True
)


# =====================================================
# 15. RUN AI AGENT
# =====================================================

if run_agent:

    st.session_state.pop("agent_result", None)

    if not customer_message.strip():

        st.error(
            "Please enter the customer's return message."
        )

    elif not orders:

        st.error(
            "Order database is empty or unavailable."
        )

    else:

        try:

            client = get_gemini_client()

            with st.spinner(
                "Understanding the customer request..."
            ):

                extracted = extract_customer_details(
                    client,
                    customer_message
                )


            raw_order_id = (
                manual_order_id
                if manual_order_id.strip()
                else extracted.get("order_id")
            )

            order_id = normalize_order_id(raw_order_id)


            if not order_id:

                st.error(
                    "Order ID could not be identified. "
                    "Please enter an ID such as RG1001."
                )

                st.stop()


            order = find_order(order_id, orders)


            if not order:

                st.error(
                    f"Order {order_id} was not found. "
                    "No pickup ticket was generated."
                )

                st.stop()


            extracted["item_name"] = order["item_name"]


            if resolution_override == "Use customer message":

                resolution = str(
                    extracted.get("resolution") or "Bank refund"
                ).strip()

            else:

                resolution = resolution_override


            if resolution not in [
                "Replacement",
                "Bank refund"
            ]:

                resolution = "Bank refund"


            reason = str(
                extracted.get("return_reason") or ""
            )

            photo_notes = str(
                extracted.get("photo_notes") or ""
            )


            image_result = None
            image_error = None


            if uploaded_image:

                with st.spinner(
                    "Reviewing the product photograph..."
                ):

                    try:

                        image_result = analyze_product_image(
                            client,
                            uploaded_image
                        )

                    except Exception as error:

                        image_error = str(error)


            decision = evaluate_return(
                order,
                reason,
                photo_notes,
                extracted,
                image_result
            )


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
                "The AI analysis could not be completed. "
                "No automatic approval was issued."
            )

            with st.expander("Technical details"):

                st.text(str(error))


# =====================================================
# 16. DISPLAY RESULTS
# =====================================================

if "agent_result" in st.session_state:

    result = st.session_state["agent_result"]

    order = result["order"]

    extracted = result["extracted"]

    decision = result["decision"]

    image_result = result["image_result"]

    status = decision["status"]


    st.markdown(
        "<div class='rg-divider'></div>"
        "<div class='rg-card-title'>02 · Return assessment</div>",
        unsafe_allow_html=True
    )


    # Order summary metrics

    a, b, c = st.columns(3)

    with a:

        st.metric(
            "Order ID",
            order["order_id"]
        )

    with b:

        st.metric(
            "Product",
            order["item_name"]
        )

    with c:

        age = decision["order_age"]

        st.metric(
            "Purchase age",
            f"{age} days" if age is not None else "Unknown"
        )


    # Customer information card

    st.markdown(
        "<div class='rg-card'>",
        unsafe_allow_html=True
    )

    st.markdown(
        "<div class='rg-card-title'>Customer information</div>",
        unsafe_allow_html=True
    )


    d1, d2 = st.columns(2)


    with d1:

        st.markdown(
            f"""
            <div class='rg-label'>Customer</div>
            <div class='rg-value'>
                {order.get('customer_name', 'Not available')}
            </div>
            """,
            unsafe_allow_html=True
        )


        reason = str(
            extracted.get("return_reason") or ""
        ).strip()


        st.markdown(
            f"""
            <div class='rg-label' style='margin-top:13px'>
                Return reason
            </div>
            <div class='rg-value'>
                {reason if reason else 'Not provided'}
            </div>
            """,
            unsafe_allow_html=True
        )


    with d2:

        st.markdown(
            f"""
            <div class='rg-label'>Requested resolution</div>
            <div class='rg-value'>
                {result['resolution']}
            </div>
            """,
            unsafe_allow_html=True
        )


        confidence = str(
            extracted.get("extraction_confidence") or "Not available"
        ).title()


        st.markdown(
            f"""
            <div class='rg-label' style='margin-top:13px'>
                Extraction confidence
            </div>
            <div class='rg-value'>
                {confidence}
            </div>
            """,
            unsafe_allow_html=True
        )


    st.markdown(
        "</div>",
        unsafe_allow_html=True
    )


    # Product image assessment card

    st.markdown(
        "<div class='rg-card'>",
        unsafe_allow_html=True
    )

    st.markdown(
        "<div class='rg-card-title'>Product image assessment</div>",
        unsafe_allow_html=True
    )


    if image_result:

        condition = str(
            image_result.get("visible_condition") or "unclear"
        ).replace("_", " ").title()

        observations = str(
            image_result.get("observations") or "No observations returned."
        )

        image_confidence = str(
            image_result.get("confidence") or "low"
        ).title()

        human_review = image_result.get(
            "human_review_required",
            True
        )


        x, y = st.columns([1, 2])


        with x:

            st.markdown(
                f"""
                <div class='rg-label'>Visible condition</div>
                <div class='rg-value'>{condition}</div>
                """,
                unsafe_allow_html=True
            )


            st.markdown(
                f"""
                <div class='rg-label' style='margin-top:12px'>
                    Confidence
                </div>
                <div class='rg-value'>{image_confidence}</div>
                """,
                unsafe_allow_html=True
            )


        with y:

            st.markdown(
                f"""
                <div class='rg-label'>AI observations</div>
                <div class='rg-muted'>{observations}</div>
                """,
                unsafe_allow_html=True
            )


        st.caption(
            "Human verification: Required"
            if human_review
            else "Human verification: Not flagged by image assessment"
        )


    elif result["image_error"]:

        st.warning(
            "Image analysis could not be completed. "
            "The request has not been automatically approved."
        )


    else:

        st.info(
            "No photograph was provided. Manual review is required."
        )


    st.markdown(
        "</div>",
        unsafe_allow_html=True
    )


    # =================================================
    # APPROVED RETURN
    # =================================================

    if status == "Approved":

        st.markdown(
            """
            <div class='rg-status rg-approved'>
                <div class='rg-status-title'>
                    ✓ RETURN APPROVED
                </div>
                <div>
                    All configured return-policy checks passed.
                    A demo reverse-pickup ticket is ready.
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )


        ticket = generate_pickup_ticket(
            order,
            result["resolution"]
        )


        st.markdown(
            "<div class='rg-card'>",
            unsafe_allow_html=True
        )

        st.markdown(
            "<div class='rg-card-title'>Reverse pickup dispatch</div>",
            unsafe_allow_html=True
        )


        t1, t2 = st.columns(2)


        with t1:

            st.markdown(
                f"""
                <div class='rg-label'>Dispatch ticket</div>
                <div class='rg-value'>{ticket['ticket_id']}</div>
                """,
                unsafe_allow_html=True
            )


            st.markdown(
                f"""
                <div class='rg-label' style='margin-top:12px'>
                    Order
                </div>
                <div class='rg-value'>{ticket['order_id']}</div>
                """,
                unsafe_allow_html=True
            )


        with t2:

            st.markdown(
                f"""
                <div class='rg-label'>Pickup status</div>
                <div class='rg-value'>{ticket['pickup_status']}</div>
                """,
                unsafe_allow_html=True
            )


            st.markdown(
                f"""
                <div class='rg-label' style='margin-top:12px'>
                    Resolution
                </div>
                <div class='rg-value'>{ticket['resolution']}</div>
                """,
                unsafe_allow_html=True
            )


        st.markdown(
            "</div>",
            unsafe_allow_html=True
        )


        # Replacement bonus credit

        if ticket["voucher_code"]:

            v1, v2 = st.columns([1, 2])


            with v1:

                st.metric(
                    "5% replacement credit",
                    f"₹{ticket['bonus_store_credit']:.2f}"
                )


            with v2:

                st.markdown(
                    """
                    <div class='rg-card'>
                        <div class='rg-label'>
                            Bonus voucher code
                        </div>
                    """,
                    unsafe_allow_html=True
                )


                st.markdown(
                    f"""
                    <div class='rg-value'
                         style='font-size:19px;letter-spacing:1px'>
                        {ticket['voucher_code']}
                    </div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )


        # Download pickup ticket

        st.download_button(
            "Download pickup ticket",
            data=json.dumps(ticket, indent=2),
            file_name=f"{ticket['ticket_id']}.json",
            mime="application/json"
        )


        with st.expander("View technical dispatch payload"):

            st.json(ticket)


    # =================================================
    # REJECTED RETURN
    # =================================================

    elif status == "Rejected":

        st.markdown(
            """
            <div class='rg-status rg-rejected'>
                <div class='rg-status-title'>
                    ✕ RETURN REJECTED
                </div>
                <div>
                    The request does not meet the configured
                    store return policy.
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )


        st.markdown(
            """
            <div class='rg-card'>
                <div class='rg-card-title'>Policy reasons</div>
            """,
            unsafe_allow_html=True
        )


        for item in decision["rejection_reasons"]:

            st.markdown(f"- {item}")


        st.markdown(
            "</div>",
            unsafe_allow_html=True
        )


    # =================================================
    # MANUAL REVIEW
    # =================================================

    else:

        st.markdown(
            """
            <div class='rg-status rg-review'>
                <div class='rg-status-title'>
                    ! MANUAL REVIEW REQUIRED
                </div>
                <div>
                    More information or human verification
                    is needed before a return decision can be made.
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )


        st.markdown(
            """
            <div class='rg-card'>
                <div class='rg-card-title'>
                    Items requiring attention
                </div>
            """,
            unsafe_allow_html=True
        )


        for item in decision["review_reasons"]:

            st.markdown(f"- {item}")


        st.markdown(
            "</div>",
            unsafe_allow_html=True
        )


    # =================================================
    # CUSTOMER EMAIL
    # =================================================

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


        st.markdown(
            "<div class='rg-card-title'>Customer communication</div>",
            unsafe_allow_html=True
        )


        st.text_area(
            "Customer email draft",
            value=email,
            height=210,
            key="customer_email_preview"
        )


        st.download_button(
            "Download customer email",
            data=email,
            file_name=f"Return_Update_{order['order_id']}.txt",
            mime="text/plain"
        )


        st.caption(
            "No pickup ticket has been generated for this request."
        )


    # Technical information

    with st.expander(
        "View extracted AI data and policy evaluation"
    ):

        st.json({
            "extracted_customer_details": extracted,
            "policy_decision": decision,
            "image_assessment": image_result
        })


    st.caption(
        "Demo environment: pickup tickets and vouchers are simulated. "
        "Human verification is required for uncertain evidence."
    )


# =====================================================
# 17. MOCK ORDER HISTORY
# =====================================================

with st.expander("View mock order history"):

    if orders:

        display_orders = [

            {
                "Order ID": item.get("order_id"),
                "Customer": item.get("customer_name"),
                "Product": item.get("item_name"),
                "Category": item.get("category"),
                "Purchase date": item.get("purchase_date"),
                "Status": item.get("status"),
                "Returnable": item.get("returnable")
            }

            for item in orders

        ]


        st.dataframe(
            display_orders,
            use_container_width=True,
            hide_index=True
        )


    else:

        st.warning(
            "No order records available."
        )


# =====================================================
# 18. FOOTER
# =====================================================

st.markdown(
    """
    <div style='
        text-align:center;
        color:#9A9096;
        font-size:12px;
        padding:25px 0 5px
    '>
        RETURNGUARD AI · GEMINI-POWERED D2C RETURN AUTOMATION
    </div>
    """,
    unsafe_allow_html=True
)