
import pytest
from datetime import date, timedelta

from app import (
    evaluate_return,
    normalize_order_id,
    find_order
)


# --------------------------------
# Reusable test data
# --------------------------------

def create_order(
    days_ago=2,
    returnable=True,
    category="clothing"
):

    return {
        "order_id": "RG1001",
        "customer_name": "Aarav Sharma",
        "item_name": "Cotton T-Shirt",
        "category": category,
        "purchase_date": (
            date.today() - timedelta(days=days_ago)
        ).isoformat(),
        "price": 799,
        "returnable": returnable,
        "status": "delivered"
    }


def create_extracted_data(
    explicitly_used=False,
    confidence="high"
):

    return {
        "explicitly_used": explicitly_used,
        "extraction_confidence": confidence
    }


def create_image_result():

    return {
        "visible_condition": "no_obvious_damage",
        "observations": "No obvious visible damage.",
        "confidence": "high",
        "human_review_required": False
    }


# --------------------------------
# TEST 1: Valid return
# --------------------------------

def test_valid_return_is_approved():

    order = create_order()

    result = evaluate_return(
        order,
        "Wrong size, product is unused.",
        "Tags attached.",
        create_extracted_data(),
        create_image_result()
    )

    assert result["status"] == "Approved"
    assert result["rejection_reasons"] == []
    assert result["review_reasons"] == []


# --------------------------------
# TEST 2: Expired return
# --------------------------------

def test_expired_return_is_rejected():

    order = create_order(days_ago=10)

    result = evaluate_return(
        order,
        "Product is not suitable.",
        "Tags attached.",
        create_extracted_data(),
        create_image_result()
    )

    assert result["status"] == "Rejected"

    assert any(
        "expired" in reason.lower()
        for reason in result["rejection_reasons"]
    )


# --------------------------------
# TEST 3: Non-returnable category
# --------------------------------

def test_non_returnable_product_is_rejected():

    order = create_order(
        days_ago=2,
        returnable=False,
        category="personal_care"
    )

    result = evaluate_return(
        order,
        "I want to return this product.",
        "Product photograph available.",
        create_extracted_data(),
        create_image_result()
    )

    assert result["status"] == "Rejected"

    assert any(
        "non-returnable" in reason.lower()
        for reason in result["rejection_reasons"]
    )


# --------------------------------
# TEST 4: Used product
# --------------------------------

def test_used_product_is_rejected():

    order = create_order()

    result = evaluate_return(
        order,
        "I used this product and want to return it.",
        "Product has visible signs of use.",
        create_extracted_data(
            explicitly_used=True
        ),
        create_image_result()
    )

    assert result["status"] == "Rejected"

    assert any(
        "used" in reason.lower()
        for reason in result["rejection_reasons"]
    )


# --------------------------------
# TEST 5: Missing photograph
# --------------------------------

def test_missing_photo_requires_manual_review():

    order = create_order()

    result = evaluate_return(
        order,
        "Wrong size, product is unused.",
        "",
        create_extracted_data(),
        None
    )

    assert result["status"] == "Manual Review"

    assert any(
        "photograph" in reason.lower()
        for reason in result["review_reasons"]
    )


# --------------------------------
# TEST 6: Gemini null values
# --------------------------------

def test_null_values_do_not_crash():

    order = create_order()

    result = evaluate_return(
        order,
        None,
        None,
        {
            "explicitly_used": False,
            "extraction_confidence": None
        },
        None
    )

    assert result["status"] == "Manual Review"
    assert result["review_reasons"]


# --------------------------------
# TEST 7: Low-confidence image
# --------------------------------

def test_uncertain_image_requires_review():

    order = create_order()

    image = {
        "visible_condition": "unclear",
        "observations": "Image is blurry.",
        "confidence": "low",
        "human_review_required": True
    }

    result = evaluate_return(
        order,
        "Wrong size.",
        "",
        create_extracted_data(),
        image
    )

    assert result["status"] == "Manual Review"


# --------------------------------
# TEST 8: Order ID normalization
# --------------------------------

def test_order_id_removes_punctuation():

    assert normalize_order_id("RG1001.") == "RG1001"

    assert normalize_order_id("rg1001") == "RG1001"

    assert normalize_order_id("RG 1001") == "RG1001"


# --------------------------------
# TEST 9: Order lookup
# --------------------------------

def test_order_lookup():

    orders = [create_order()]

    result = find_order("RG1001.", orders)

    assert result is not None
    assert result["order_id"] == "RG1001"


# --------------------------------
# TEST 10: Invalid order ID
# --------------------------------

def test_invalid_order_id():

    assert normalize_order_id("INVALID123") == ""

    assert find_order("INVALID123", []) is None
