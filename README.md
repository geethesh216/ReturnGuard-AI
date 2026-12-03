# 📦 ReturnGuard AI

### Intelligent E-Commerce Return Fraud and Verification Agent

ReturnGuard AI is an AI-powered return management system designed to help Direct-to-Consumer (D2C) e-commerce brands automate customer return verification, identify potentially invalid return requests, and reduce manual workload.

Built using Python, Google Gemini AI and Streamlit, the system combines intelligent customer message extraction, product image analysis and rule-based policy verification to make transparent and explainable return decisions.

Developed for the **Ziro.digital FDE @ Campus – AI Agent Development Round 2026**.

---

## 1. Problem Statement

E-commerce businesses frequently experience financial losses due to invalid return requests, including used products, expired return windows and non-returnable product categories.

Customer support executives spend significant time manually reviewing customer messages, checking purchase records, examining product photographs and verifying return policies.

ReturnGuard AI addresses this problem by automating the return verification workflow while ensuring that uncertain cases are escalated for human verification rather than making unreliable decisions.

### Target Users

- D2C e-commerce brands
- Customer support executives
- Warehouse dispatch coordinators
- Return management teams

---

## 2. Key Features

### Intelligent Customer Message Extraction

Uses Google Gemini AI to extract structured information from unstructured customer messages:

- Order ID
- Product name
- Return reason
- Product condition and photo notes
- Preferred resolution
- Reported product usage
- Extraction confidence

### Automated Order Verification

Retrieves customer order information from a mock JSON database and verifies:

- Order ID validity
- Purchase date
- Product category
- Delivery status
- Return eligibility
- Product price

### AI-Powered Product Image Analysis

Uses Gemini's multimodal capabilities to examine uploaded product photographs and identify:

- Visible product damage
- Possible signs of usage
- Unclear photographic evidence
- Visible product condition
- Image assessment confidence

The system does not assume that a product is unused simply because it appears new.

### Return Policy Verification

A deterministic Python policy engine evaluates each request using the following demo store policies:

- Returns must be requested within seven days of purchase.
- The product must belong to a returnable category.
- The order must be marked as delivered.
- Explicitly used, worn, washed or consumed products are rejected.
- Missing or uncertain evidence requires manual verification.

### Intelligent Decision Making

The agent produces three possible decisions:

| Status | Description |
|--------|-------------|
| Approved | Return request satisfies the policy and evidence checks. |
| Rejected | Return request violates one or more store policies. |
| Manual Review | Available information is insufficient or uncertain. |

### Reverse Pickup Ticket Generation

For approved returns, the agent generates a structured reverse-pickup dispatch ticket containing:

- Unique pickup ticket ID
- Order ID
- Customer name
- Product details
- Product category
- Pickup status
- Demo pickup address
- Preferred resolution
- Creation timestamp

### Automated Customer Communication

For rejected requests, the system generates a professional customer explanation email describing the applicable policy violations.

For uncertain requests, it generates a review notification explaining why additional verification is necessary.

### 5% Replacement Bonus Voucher

Customers who choose a replacement instead of a bank refund receive a simulated store credit voucher worth 5% of the original product price.

Example:

- Product price: ₹2,000
- Selected resolution: Replacement
- Bonus store credit: ₹100
- Voucher format: REPLACE5-XXXXXX

This feature encourages product replacements and helps demonstrate a potential customer retention strategy.

---

## 3. Technology Stack

| Technology | Purpose |
|------------|---------|
| Python | Backend logic and agent orchestration |
| Streamlit | Interactive web application |
| Google Gemini AI | Customer message extraction and image analysis |
| Google GenAI SDK | Gemini API integration |
| JSON | Mock order database and structured outputs |
| Pillow | Image processing dependency |
| Pandas | Data handling dependency |
| Pytest | Automated unit testing |
| GitHub | Source code management |

---

## 4. System Architecture

```mermaid
flowchart TD
    A[Customer Return Request] --> B[Gemini AI Message Extraction]
    B --> C[Order ID Verification]
    C --> D[Mock JSON Order Database]
    D --> E[Product and Purchase Verification]
    E --> F[Gemini Product Image Analysis]
    F --> G[Rule-Based Return Policy Engine]
    G --> H{Return Decision}
    H -->|Approved| I[Generate Reverse Pickup Ticket]
    H -->|Rejected| J[Generate Policy Explanation Email]
    H -->|Uncertain Evidence| K[Manual Review]
    I --> L{Replacement Selected?}
    L -->|Yes| M[Generate 5% Bonus Voucher]
    L -->|No| N[Bank Refund Resolution]
```

### Architecture Overview

ReturnGuard AI follows a hybrid AI and rule-based architecture.

Google Gemini handles natural language understanding and visual evidence interpretation, while the Python policy engine makes the final eligibility decision using predefined store rules.

This separation improves transparency and prevents the language model from independently overriding business policies.

---

## 5. Agent Workflow

### Step 1: Customer Input

The customer support executive provides the customer's return request message and available product evidence.

### Step 2: Information Extraction

Gemini AI converts the customer message into structured information for further processing.

### Step 3: Order Verification

The extracted order ID is normalized and matched against the mock order database.

### Step 4: Product Image Analysis

If a product photograph is available, Gemini examines its visible condition and returns structured observations.

### Step 5: Policy Evaluation

The Python policy engine evaluates the purchase date, product eligibility, delivery status, reported usage and evidence confidence.

### Step 6: Decision Generation

The agent determines whether the request should be approved, rejected or forwarded for manual review.

### Step 7: Output Generation

Depending on the decision, the system generates a pickup ticket, rejection email or manual review notification.

### Step 8: Replacement Incentive

If an approved customer selects replacement, the system generates a 5% bonus store credit voucher.

---

## 6. Project Structure

```text
ReturnGuard-AI/
│
├── app.py
├── orders.json
├── requirements.txt
├── test_return_logic.py
├── README.md
└── .gitignore
```

### File Description

| File | Description |
|------|-------------|
| app.py | Main application, Gemini integration and return policy engine |
| orders.json | Mock customer order database |
| requirements.txt | Required Python dependencies |
| test_return_logic.py | Automated policy verification tests |
| README.md | Project documentation |
| .gitignore | Prevents unnecessary and sensitive files from being uploaded |

---

## 7. Installation Instructions

### Prerequisites

- Python 3.10 or later recommended
- Git
- Google Gemini API key
- Internet connection

### Step 1: Clone the Repository

```bash
git clone https://github.com/geethesh216/ReturnGuard-AI.git
```

### Step 2: Navigate to the Project Directory

```bash
cd ReturnGuard-AI
```

### Step 3: Create a Virtual Environment

```bash
python3 -m venv venv
```

### Step 4: Activate the Virtual Environment

For macOS and Linux:

```bash
source venv/bin/activate
```

For Windows:

```bash
venv\Scripts\activate
```

### Step 5: Install Dependencies

```bash
pip install -r requirements.txt
```

---

## 8. Gemini API Configuration

### Step 1: Generate an API Key

Visit Google AI Studio:

https://aistudio.google.com/apikey

Sign in using your Google account and generate a Gemini API key.

### Step 2: Create a Streamlit Secrets File

Create a folder named `.streamlit` inside the project directory.

Inside the folder, create a file named `secrets.toml`.

The file structure should be:

```text
ReturnGuard-AI/
└── .streamlit/
    └── secrets.toml
```

Add your API key:

```toml
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
```

Replace the placeholder with your actual API key.

### Security Note

Never upload your Gemini API key or `secrets.toml` file to GitHub.

The secrets file should be excluded using `.gitignore`.

---

## 9. Running the Application

Run the following command:

```bash
streamlit run app.py
```

The application will open in your browser.

Default local URL:

http://localhost:8501

### How to Use

1. Open the ReturnGuard AI dashboard.
2. Enter a customer return request.
3. Provide the order ID and return reason.
4. Upload a product photograph.
5. Select or specify the preferred resolution.
6. Submit the request for verification.
7. Review the generated decision and supporting explanation.
8. Obtain the generated pickup ticket, customer email or replacement voucher when applicable.

---

## 10. Example Customer Request

```text
Hello, I would like to return my Cotton T-Shirt.

My order ID is RG1001.

The size does not fit me properly. The product is unused
and the original tags are attached.

I would prefer a replacement instead of a bank refund.
```

### Expected Output

For an eligible order with sufficient supporting evidence:

```text
Decision: Approved

Return Window: Valid
Product Category: Returnable
Product Usage: Not explicitly reported
Resolution: Replacement
Bonus Store Credit: 5%
Pickup Status: Requested - Demo
```

The actual decision depends on the order database, current purchase-date eligibility and image assessment.

---

## 11. Testing Strategy

ReturnGuard AI includes automated unit tests using Pytest to validate the return policy engine and order verification logic.

The tests use simulated order records and AI extraction results to evaluate different scenarios without requiring live Gemini responses for each policy test.

### Run Automated Tests

```bash
python -m pytest test_return_logic.py -v
```

### Test Scenarios

| Test Case | Expected Result |
|-----------|-----------------|
| Eligible return with sufficient evidence | Approved |
| Return window expired | Rejected |
| Non-returnable product category | Rejected |
| Customer explicitly reports product usage | Rejected |
| Missing product photograph | Manual Review |
| Missing or null extracted information | Manual Review |
| Low-confidence product image | Manual Review |
| Order ID contains punctuation or spaces | Correctly normalized |
| Valid order lookup | Matching order retrieved |
| Invalid order ID | No matching order |

The repository includes ten automated test cases covering these scenarios.

---

## 12. Safe Failure Handling

An important design objective of ReturnGuard AI is to avoid making unreliable return decisions when the available evidence is insufficient.

### Example: Missing Product Photograph

Consider a customer requesting a return for an unused product within the permitted return window but failing to provide a product photograph.

Although the order may satisfy the basic eligibility rules, the system cannot complete its evidence verification.

### Expected System Response

```text
Decision: Manual Review

Reason:
Product photograph is missing or image analysis failed.

Action:
Additional verification is required before approval.
No reverse pickup is scheduled.
```

Instead of automatically approving the request or accusing the customer of fraud, the system escalates the case for human verification.

This reduces the risk of incorrect approvals and unfair customer rejections.

### Additional Safety Measures

- Missing customer information is not intentionally fabricated.
- Invalid purchase dates are rejected.
- Uncertain image assessments require human verification.
- Missing return reasons trigger manual review.
- Final eligibility decisions are controlled by predefined Python rules.
- Product photographs are not treated as conclusive proof of previous usage.
- API credentials are stored separately from source code.

---

## 13. Advantages

- Reduces repetitive manual return verification.
- Helps identify policy-violating return requests.
- Provides transparent decision explanations.
- Supports consistent return policy enforcement.
- Improves customer communication.
- Supports human verification for uncertain cases.
- Encourages replacements through bonus store credit.
- Provides structured dispatch information for warehouse teams.

---

## 14. Limitations

- The application uses a mock JSON database rather than a production order management system.
- Image analysis cannot conclusively establish whether a product has previously been used.
- Gemini API availability and response quality may affect extraction and image analysis.
- Pickup tickets and vouchers are simulated.
- Generated emails are drafts and are not automatically sent.
- Real courier dispatch, payment refunds and voucher redemption are not integrated.
- The current return policy represents a simplified demonstration policy.

---

## 15. Future Enhancements

- Integration with Shopify and WooCommerce.
- Real-time order management database integration.
- Courier API integration for reverse pickup scheduling.
- Automated customer email delivery.
- Configurable return policies for different brands.
- Duplicate return request detection.
- Customer return history analysis.
- Advanced fraud risk scoring.
- Real-time return analytics dashboard.
- Multilingual customer support.
- Secure role-based authentication.

---

## 16. Live Demo

Streamlit Application: https://returnguard-ai-jrtjzaxc5cqemmwp8i7jzq.streamlit.app/

GitHub Repository:
https://github.com/geethesh216/ReturnGuard-AI

Demo Video: https://youtu.be/LERC9_nCR5Q?si=U9LeJXTWr0lLMwut

---

## 17. Conclusion

ReturnGuard AI demonstrates how generative AI and deterministic business rules can work together to automate e-commerce return verification.

By combining natural language processing, multimodal image analysis, structured order verification and explainable policy decisions, the system provides a practical approach to reducing manual workload and potentially invalid return approvals.

The human review mechanism ensures that uncertain cases are handled responsibly, while the replacement bonus voucher demonstrates an additional customer retention opportunity.

---

## 18. Developer

**Geethesh Gowtham Podugu**

B.E. Computer Science and Engineering  
Specialization in Artificial Intelligence and Robotics  
Sathyabama Institute of Science and Technology, Chennai

GitHub: https://github.com/geethesh216

---

Developed for the Ziro.digital FDE @ Campus AI Agent Development Round 2026.
