"""All custom CSS for the AirAware Streamlit frontend."""

CUSTOM_CSS = """
<style>
    .stApp {
        background-color: #f7f8fa;
    }
 
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2rem;
        padding-left: 1.8rem;
        padding-right: 1.8rem;
    }
 
    [data-testid="stSidebar"] {
        background-color: #edf2ef;
        border-right: 1px solid #e3e7e4;
    }
 
    div[data-testid="stMetric"] {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        padding: 0 !important;
    }
 
    .soft-box {
        background: #f7f8fa;
        border: 1px solid #e5e7eb;
        border-radius: 22px;
        min-height: 38px;
        margin-bottom: 18px;
    }
 
    [class*="st-key-pollutant_card_"] {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 18px;
        overflow: hidden;
        margin-bottom: 14px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.04);
        transition: transform 0.18s ease, box-shadow 0.18s ease;
        padding: 0 !important;
    }
    [class*="st-key-pollutant_card_"]:hover {
        transform: translateY(-3px);
        box-shadow: 0 6px 18px rgba(0,0,0,0.08);
    }
    [class*="st-key-pollutant_card_"] > div {
        padding: 0 !important;
        gap: 0 !important;
    }
    [class*="st-key-pollutant_card_"] [data-testid="stImage"],
    [class*="st-key-pollutant_card_"] [data-testid="stImage"] > div,
    [class*="st-key-pollutant_card_"] [data-testid="stImage"] > div > div,
    [class*="st-key-pollutant_card_"] [data-testid="stImage"] > div > div > div {
        margin: 0 !important;
        padding: 0 !important;
        width: 600px !important;
        height: 200px !important;
        overflow: hidden !important;
    }
    [class*="st-key-pollutant_card_"] [data-testid="stImage"] img {
        border-radius: 18px 18px 0 0;
        display: block;
        width: 100% !important;
        max-width: 100% !important;
        height: 200px !important;
        object-fit: cover !important;
        object-position: center !important;
    }
    .pollutant-card-body {
        padding: 14px 16px 10px;
    }
    .pollutant-title {
        color: #1f2937;
        font-size: 20px;
        font-weight: 700;
        margin-bottom: 6px;
        line-height: 1.3;
        flex-shrink: 0;
    }
    .pollutant-desc {
        color: #6b7280;
        font-size: 15px;
        line-height: 1.5;
        flex: 1;
        height: 180px;
    }
    .pollutant-footer {
        display: flex;
        align-items: center;
        justify-content: space-between;
        border-top: 1px solid #f3f4f6;
        flex-shrink: 0;
        height: 130px;
    }
    .pollutant-footer-label {
        font-size: 13px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        color: #9ca3af;
        margin-bottom: 2px;
    }
    .pollutant-footer-value {
        font-size: 13px;
        font-weight: 700;
        color: #1f2937;
    }
 
    .badge-good {
        display: inline-block;
        background: #dff3e5;
        color: #2d7a46;
        border-radius: 999px;
        padding: 5px 12px;
        font-size: 18px;
        font-weight: 600;
    }

    .badge-moderate {
        display: inline-block;
        background: #f7e8bf;
        color: #9a6400;
        border-radius: 999px;
        padding: 5px 12px;
        font-size: 18px;
        font-weight: 600;
    }

    .badge-high {
        display: inline-block;
        background: #f8dede;
        color: #b83a32;
        border-radius: 999px;
        padding: 5px 12px;
        font-size: 18px;
        font-weight: 600;
    }

    .pollutant-footer-badge {
        flex: 1;
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 10px 6px;
        border-right: 1px solid #f3f4f6;
    }
    
    /* View Trend button */
    [class*="st-key-pollutant_card_"] .stButton > button[kind="secondary"] {
        width: 100% !important;
        border: none !important;
        border-top: 1px solid #f3f4f6 !important;
        border-radius: 0 !important;
        background: #fafbfc !important;
        color: #6b7280 !important;
        font-size: 13px !important;
        font-weight: 600 !important;
        padding: 10px 0 !important;
        margin: 0 !important;
        cursor: pointer !important;
        transition: background 0.15s ease, color 0.15s ease !important;
    }
    [class*="st-key-pollutant_card_"] .stButton > button[kind="secondary"]:hover {
        background: #f0f2f5 !important;
        color: #374151 !important;
    }

    /* Trend chart area inside card */
    .trend-chart-title {
        font-size: 13px;
        font-weight: 700;
        color: #374151;
        padding: 12px 16px 4px;
        letter-spacing: 0.2px;
    }
    [class*="st-key-pollutant_card_"] [data-testid="stVegaLiteChart"],
    [class*="st-key-pollutant_card_"] [data-testid="stArrowVegaLiteChart"] {
        width: 90% !important;
        margin-left: auto !important;
        margin-right: auto !important;
        padding: 0 !important;
        display: block !important;
    }
    [class*="st-key-pollutant_card_"] div:has(> [data-testid="stVegaLiteChart"]),
    [class*="st-key-pollutant_card_"] div:has(> [data-testid="stArrowVegaLiteChart"]) {
        display: flex !important;
        justify-content: center !important;
    }
    .trend-stats-row {
        display: flex;
        justify-content: space-around;
        padding: 8px 16px 14px;
        border-top: 1px solid #f3f4f6;
    }
    .trend-stat {
        text-align: center;
        height: 70px;
    }
    .trend-stat-label {
        display: block;
        font-size: 11px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        color: #9ca3af;
        margin-bottom: 2px;
    }
    .trend-stat-value {
        font-size: 16px;
        font-weight: 700;
        color: #1f2937;
    }

    .pollutant-footer-reading {
        flex: 1;
        text-align: center;
        padding: 10px 6px;
    }
 
    .section-title {
        color: #1f2937;
        font-size: 17px;
        font-weight: 700;
        margin-top: 6px;
        margin-bottom: 14px;
    }
 
    .right-title {
        color: #1f2937;
        font-size: 16px;
        font-weight: 700;
        margin-bottom: 10px;
    }
 
    .facts-box {
        padding-top: 2px;
        padding-bottom: 10px;
    }
 
    .facts-box p {
        font-size: 16px;
        color: #2b3440;
        margin-bottom: 18px;
    }
 
    .recommend-box {
        background: #f9eeee;
        border: 1px solid #efb4b0;
        border-radius: 20px;
        padding: 18px 16px;
        margin-top: 8px;
        margin-bottom: 22px;
    }
 
    .recommend-title {
        color: #b3322f;
        font-size: 16px;
        font-weight: 700;
        margin-bottom: 8px;
    }
 
    .recommend-text {
        color: #b3322f;
        font-size: 15px;
        line-height: 1.55;
        font-weight: 500;
    }
 
    .plain-text-box {
        color: #374151;
        font-size: 16px;
        line-height: 1.75;
        margin-top: 6px;
    }
 
    .sidebar-app-title {
        font-size: 19px;
        font-weight: 700;
        color: #2c3440;
        margin-bottom: 4px;
    }
 
    .sidebar-subtitle {
        color: #7a828c;
        font-size: 14px;
        margin-bottom: 16px;
    }

    /* Sidebar Navigation */
    .sidebar-nav-section {
        font-size: 11px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        color: #9ca3af;
        padding: 8px 0 6px 4px;
        margin-top: 8px;
    }
    .sidebar-divider {
        border: none;
        border-top: 1px solid #d1d5db;
        margin: 12px 0;
    }
    [data-testid="stSidebar"] .stButton > button {
        width: 100%;
        text-align: left;
        justify-content: flex-start;
        padding: 10px 14px;
        border-radius: 10px;
        font-size: 14px;
        font-weight: 500;
        margin-bottom: 4px;
        border: 1px solid transparent;
        transition: all 0.15s ease;
    }
    [data-testid="stSidebar"] .stButton > button[kind="secondary"] {
        background: transparent;
        color: #374151;
        border-color: transparent;
    }
    [data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {
        background: #e5e7eb;
        border-color: #d1d5db;
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background: #10a37f;
        color: #ffffff;
        border-color: #10a37f;
        font-weight: 600;
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"]:hover {
        background: #0d8a6a;
        border-color: #0d8a6a;
    }
    [data-testid="stSidebar"] .stButton > button p {
        margin: 0;
    }

    .metric-panel-title {
        color: #1f2937;
        font-size: 18px;
        font-weight: 700;
        margin-bottom: 12px;
        margin-top: 6px;
    }

    .alert-card {
        background: #7a7a16;
        color: white;
        padding: 16px 18px;
        border-radius: 14px;
        margin-bottom: 14px;
        font-weight: 500;
        line-height: 1.4;
    }

    /* ---- Health Profile Cards (Participant-style) ---- */
    .health-profile-card {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        padding: 20px 24px;
        margin-bottom: 16px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .hp-header {
        display: flex;
        align-items: center;
        gap: 14px;
        margin-bottom: 20px;
        position: relative;
    }
    .hp-avatar {
        width: 48px;
        height: 48px;
        border-radius: 50%;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 20px;
        font-weight: 600;
    }
    .hp-header-info {
        flex: 1;
    }
    .hp-name {
        font-size: 16px;
        font-weight: 600;
        color: #1f2937;
        margin-bottom: 2px;
    }
    .hp-subtitle {
        font-size: 13px;
        color: #6b7280;
    }
    .hp-menu-dots {
        color: #9ca3af;
        font-size: 16px;
        cursor: pointer;
        letter-spacing: 2px;
    }
    .hp-section-title {
        font-size: 13px;
        font-weight: 600;
        color: #374151;
        margin-bottom: 16px;
        padding-bottom: 8px;
        border-bottom: 1px solid #f3f4f6;
    }
    .hp-info-grid {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 16px;
    }
    .hp-info-item {
        display: flex;
        flex-direction: column;
        gap: 4px;
    }
    .hp-info-label {
        font-size: 12px;
        color: #6b7280;
        display: flex;
        align-items: center;
        gap: 6px;
    }
    .hp-info-value {
        font-size: 14px;
        color: #1f2937;
        font-weight: 500;
    }

    .health-status-card {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        padding: 20px 24px;
        margin-bottom: 16px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .hp-status-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 16px;
    }
    .hp-status-title {
        font-size: 15px;
        font-weight: 600;
        color: #1f2937;
    }
    .hp-edit-icon {
        color: #9ca3af;
        font-size: 14px;
        cursor: pointer;
    }
    .hp-status-section {
        margin-bottom: 12px;
    }
    .hp-status-label {
        font-size: 12px;
        color: #6b7280;
        margin-bottom: 8px;
    }
    .hp-current-status {
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .hp-status-badge {
        background: #fef3c7;
        color: #92400e;
        font-size: 12px;
        font-weight: 500;
        padding: 4px 12px;
        border-radius: 6px;
    }
    .hp-divider {
        height: 1px;
        background: #f3f4f6;
        margin: 16px 0;
    }
    .hp-alerts-section {
        margin-top: 12px;
    }
    .hp-alert-item {
        padding: 10px 14px;
        border-radius: 8px;
        margin-bottom: 8px;
        font-size: 13px;
        font-weight: 500;
    }
    .hp-alert-ok {
        background: #ecfdf5;
        color: #065f46;
    }
    .hp-alert-warning {
        background: #fef3c7;
        color: #92400e;
    }
    .hp-alert-info {
        background: #eff6ff;
        color: #1e40af;
    }

    .health-detail-card {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        padding: 20px 24px;
        margin-bottom: 16px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .hp-detail-title {
        font-size: 14px;
        font-weight: 600;
        color: #374151;
        margin-bottom: 14px;
        padding-bottom: 10px;
        border-bottom: 1px solid #f3f4f6;
    }
    .hp-condition-row {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 10px 0;
        border-bottom: 1px solid #f9fafb;
    }
    .hp-condition-row:last-child {
        border-bottom: none;
    }
    .hp-condition-name {
        font-size: 14px;
        color: #1f2937;
        font-weight: 500;
    }
    .hp-severity-badge {
        font-size: 11px;
        font-weight: 500;
        padding: 3px 10px;
        border-radius: 12px;
    }
    .hp-severity-mild {
        background: #ecfdf5;
        color: #065f46;
    }
    .hp-severity-moderate {
        background: #fef3c7;
        color: #92400e;
    }
    .hp-severity-severe {
        background: #fee2e2;
        color: #991b1b;
    }
    .hp-allergy-row {
        padding: 10px 0;
        border-bottom: 1px solid #f9fafb;
    }
    .hp-allergy-row:last-child {
        border-bottom: none;
    }
    .hp-allergy-plant {
        font-size: 14px;
        color: #1f2937;
        font-weight: 500;
        margin-bottom: 4px;
    }
    .hp-allergy-symptoms {
        font-size: 12px;
        color: #6b7280;
    }
    .hp-empty-state {
        color: #9ca3af;
        font-size: 13px;
        text-align: center;
        padding: 16px 0;
        font-style: italic;
    }

    /* ---- Weather card (white, matching pollutant cards) ---- */
    .weather-card {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 18px;
        padding: 22px 20px 16px;
        color: #1f2937;
        margin-top: 8px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.04);
        overflow: hidden;
    }
    .wc-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 10px;
    }
    .wc-location {
        font-size: 15px;
        font-weight: 600;
        color: #374151;
        letter-spacing: 0.3px;
    }
    .wc-hero {
        display: flex;
        align-items: center;
        gap: 14px;
        margin-bottom: 18px;
    }
    .wc-icon {
        font-size: 52px;
        line-height: 1;
    }
    .wc-temp-block {
        display: flex;
        flex-direction: column;
    }
    .wc-temp {
        font-size: 48px;
        font-weight: 800;
        line-height: 1;
        letter-spacing: -2px;
        color: #111827;
    }
    .wc-temp sup {
        font-size: 26px;
        font-weight: 400;
        vertical-align: super;
        color: #6b7280;
    }
    .wc-condition {
        font-size: 15px;
        font-weight: 500;
        color: #6b7280;
        margin-top: 4px;
    }
    .wc-stats {
        display: flex;
        justify-content: space-around;
        background: #f7f8fa;
        border-radius: 12px;
        padding: 12px 8px;
        margin-bottom: 14px;
        border: 1px solid #f3f4f6;
    }
    .wc-stat {
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 3px;
    }
    .wc-stat-icon {
        font-size: 18px;
    }
    .wc-stat-val {
        font-size: 14px;
        font-weight: 700;
        color: #1f2937;
    }
    .wc-stat-lbl {
        font-size: 11px;
        color: #9ca3af;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .wc-forecast {
        border-top: 1px solid #f3f4f6;
        padding-top: 0;
    }
    .wf-title {
        font-size: 13px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        color: #9ca3af;
        padding: 12px 0;
        cursor: pointer;
        list-style: none;
        display: flex;
        align-items: center;
        justify-content: space-between;
    }
    .wf-title::-webkit-details-marker {
        display: none;
    }
    .wc-forecast[open] .wf-title {
        margin-bottom: 4px;
        border-bottom: 1px solid #f3f4f6;
        padding-bottom: 10px;
    }
    .wf-row {
        display: flex;
        align-items: center;
        padding: 8px 0;
        border-bottom: 1px solid #f3f4f6;
    }
    .wf-row:last-child {
        border-bottom: none;
    }
    .wf-day {
        width: 44px;
        font-size: 14px;
        font-weight: 600;
        color: #1f2937;
    }
    .wf-icon {
        font-size: 20px;
        width: 32px;
        text-align: center;
    }
    .wf-cond {
        flex: 1;
        font-size: 13px;
        color: #6b7280;
        padding-left: 8px;
    }
    .wf-temps {
        font-size: 14px;
        font-weight: 700;
        color: #1f2937;
        text-align: right;
        min-width: 80px;
    }
    .wf-low {
        color: #9ca3af;
        font-weight: 500;
    }

    /* Ask AirAware chat */
    .chat-bubble-wrap {
        margin-bottom: 16px;
        clear: both;
        overflow: hidden;
    }
    .chat-bubble-wrap::after {
        content: "";
        display: table;
        clear: both;
    }
    .chat-bubble-user {
        background: #e8f0ee;
        border: 1px solid #c5d9d4;
        border-radius: 18px 18px 4px 18px;
        padding: 12px 16px;
        margin-left: 20%;
        max-width: 80%;
        float: right;
        font-size: 15px;
        color: #1f2937;
        line-height: 1.5;
    }
    .chat-bubble-user .chat-label {
        font-size: 12px;
        font-weight: 600;
        color: #4b7c6f;
        margin-bottom: 6px;
    }
    .chat-bubble-bot {
        background: #fbfbfc;
        border: 1px solid #dfe3e8;
        border-radius: 18px 18px 18px 4px;
        padding: 12px 16px;
        margin-right: 20%;
        max-width: 80%;
        float: left;
        font-size: 15px;
        color: #2b3440;
        line-height: 1.5;
    }
    .chat-bubble-bot .chat-label {
        font-size: 12px;
        font-weight: 600;
        color: #6b7280;
        margin-bottom: 6px;
    }
    .chat-timing {
        font-size: 11px;
        color: #9ca3af;
        margin-top: 8px;
    }
    .chat-timing-breakdown {
        font-size: 11px;
        color: #6b7280;
        margin-top: 6px;
        padding: 8px 12px;
        background: #f3f4f6;
        border-radius: 8px;
        cursor: pointer;
    }
    .chat-timing-breakdown summary {
        font-weight: 600;
        color: #4b5563;
        cursor: pointer;
    }
    .chat-timing-breakdown summary:hover {
        color: #1f2937;
    }
    .chat-timing-table {
        width: 100%;
        border-collapse: collapse;
        margin-top: 8px;
        font-size: 11px;
    }
    .chat-timing-table th {
        text-align: left;
        padding: 4px 8px;
        border-bottom: 1px solid #e5e7eb;
        color: #6b7280;
        font-weight: 600;
    }
    .chat-timing-table td {
        padding: 4px 8px;
        border-bottom: 1px solid #f3f4f6;
    }
    .chat-timing-table tr:last-child td {
        border-bottom: none;
        font-weight: 600;
        color: #1f2937;
    }
    .chat-timing-parallel {
        color: #059669;
        font-style: italic;
    }
    /* Chat thinking indicator: playful spinning orb + face (iPhone-style) */
    .chat-thinking-wrap {
        margin-bottom: 14px;
        clear: both;
        display: flex;
        align-items: flex-start;
        justify-content: flex-start;
    }
    .chat-thinking-bubble {
        display: inline-flex;
        align-items: center;
        gap: 12px;
        padding: 14px 18px;
        background: #fbfbfc;
        border: 1px solid #dfe3e8;
        border-radius: 18px;
        min-height: 20px;
    }
    .chat-thinking-orbit {
        position: relative;
        width: 34px;
        height: 34px;
        margin-right: 2px;
    }
    .chat-thinking-orbit .orbit {
        position: absolute;
        inset: 0;
        border-radius: 50%;
        border: 2px solid transparent;
        border-top-color: #10a37f;
        border-right-color: #10a37f;
        animation: chat-orbit-spin 1.4s linear infinite;
        box-shadow: 0 0 0 1px rgba(16, 163, 127, 0.08);
    }
    .chat-thinking-orbit .orbit-middle {
        inset: 4px;
        opacity: 0.7;
        animation-duration: 1.8s;
        animation-direction: reverse;
    }
    .chat-thinking-orbit .orbit-inner {
        inset: 8px;
        opacity: 0.5;
        animation-duration: 2.2s;
    }
    .chat-thinking-face {
        position: absolute;
        inset: 9px;
        border-radius: 50%;
        background: #ecfdf5;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        box-shadow: 0 0 0 1px rgba(16, 163, 127, 0.15);
    }
    .chat-thinking-face .face-eyes {
        position: relative;
        display: flex;
        justify-content: space-between;
        width: 14px;
        margin-bottom: 2px;
    }
    .chat-thinking-face .face-eyes::before,
    .chat-thinking-face .face-eyes::after {
        content: "";
        width: 4px;
        height: 4px;
        background: #10a37f;
        border-radius: 50%;
    }
    .chat-thinking-face .face-mouth {
        width: 12px;
        height: 6px;
        border-radius: 0 0 10px 10px;
        border: 2px solid #10a37f;
        border-top: none;
    }
    .chat-thinking-status {
        position: relative;
        display: inline-block;
        font-size: 13px;
        font-weight: 600;
        white-space: nowrap;
        color: #8b95a1;
    }
    .chat-thinking-status::after {
        content: attr(data-text);
        position: absolute;
        inset: 0;
        color: transparent;
        background: linear-gradient(90deg, #8b95a1 0%, #10a37f 38%, #8b95a1 72%);
        background-size: 240% 100%;
        -webkit-background-clip: text;
        background-clip: text;
        animation: chat-text-shimmer 2.2s cubic-bezier(0.4, 0.0, 0.2, 1) infinite;
        will-change: background-position;
        pointer-events: none;
    }
    @keyframes chat-orbit-spin {
        0% { transform: rotate(0deg); }
        100% { transform: rotate(360deg); }
    }
    @keyframes chat-text-shimmer {
        0% { background-position: 220% 0; }
        100% { background-position: -40% 0; }
    }
    .memory-indicator-row {

        max-width: 100%;
        margin-bottom: 2px;
    }
    .memory-indicator {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        margin-bottom: 4px;
        padding: 2px 8px;
        border-radius: 999px;
        background: #ecfdf5;
        border: 1px solid #a7f3d0;
        color: #047857;
        font-size: 30px;
        font-weight: 600;
        line-height: 1;
    }
    .memory-indicator .plant {
        font-size: 11px;
    }
    .chat-empty-state {
        text-align: center;
        color: #9ca3af;
        font-size: 15px;
        padding: 32px 16px;
        line-height: 1.6;
    }
    
    /* ═══════════════════════════════════════════════════════════════════════════
       COGNIVO-STYLE CHAT WELCOME SCREEN
       ═══════════════════════════════════════════════════════════════════════════ */
    .chat-welcome-container {
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 80px 40px 60px;
        text-align: center;
        min-height: 500px;
    }
    .chat-welcome-logo {
        margin-bottom: 24px;
    }
    .chat-welcome-logo svg {
        width: 60px;
        height: 60px;
    }
    .chat-welcome-title {
        font-size: 32px;
        font-weight: 500;
        color: #1f2937;
        margin: 0 0 48px 0;
        letter-spacing: -0.3px;
    }
    .chat-suggestion-cards {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 16px;
        max-width: 720px;
        width: 100%;
    }
    .chat-suggestion-card {
        background: #fafafa;
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        padding: 20px 16px;
        text-align: left;
        cursor: pointer;
        transition: all 0.2s ease;
        display: flex;
        flex-direction: column;
        gap: 12px;
    }
    .chat-suggestion-card:hover {
        border-color: #10a37f;
        background: #ffffff;
        box-shadow: 0 4px 12px rgba(16, 163, 127, 0.08);
    }
    .chat-suggestion-icon {
        width: 36px;
        height: 36px;
        background: #f3f4f6;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 18px;
    }
    .chat-suggestion-content {
        display: flex;
        flex-direction: column;
        gap: 4px;
    }
    .chat-suggestion-title {
        font-size: 14px;
        font-weight: 600;
        color: #1f2937;
        margin: 0;
    }
    .chat-suggestion-desc {
        font-size: 12px;
        color: #6b7280;
        line-height: 1.4;
        margin: 0;
    }
    .chat-side-panel {
        background: #f7f8fa;
        border: 1px solid #e5e7eb;
        border-radius: 16px;
        padding: 14px;
        margin-bottom: 14px;
    }
    .chat-side-panel-title {
        font-size: 14px;
        font-weight: 700;
        color: #374151;
        margin-bottom: 10px;
    }
    .chat-actions-panel {
        background: #f7f8fa;
        border: 1px solid #e5e7eb;
        border-radius: 16px;
        padding: 14px;
        margin-top: 8px;
    }
    .chat-actions-panel .chat-actions-title {
        font-size: 13px;
        font-weight: 600;
        color: #6b7280;
        margin-bottom: 10px;
    }
    .chat-input-area {
        background: transparent;
        border: none !important;
        border-radius: 0 !important;
        padding: 2px 0 0;
        margin-top: 2px;
    }
    /* Input bar: add gap between expander (>, +) and the text input so they don't look cramped */
    .chat-input-area + div [data-testid="stHorizontalBlock"] > div:first-child,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div .chat-input-area + div [data-testid="stHorizontalBlock"] > div:first-child {
        margin-right: 6px !important;
    }
    .st-key-chat_compose_row [data-testid="stHorizontalBlock"] {
        align-items: center !important;
        gap: 6px !important;
    }
    .st-key-chat_compose_shell {
        border: none !important;
        border-radius: 0 !important;
        background: transparent !important;
        padding: 2px 8px !important;
    }
    .st-key-chat_compose_shell .stForm {
        margin: 0 !important;
    }
    .st-key-chat_compose_shell [data-testid="stHorizontalBlock"] {
        align-items: center !important;
        gap: 4px !important;
    }
    .st-key-compose_body {
        position: relative !important;
        min-height: 36px !important;
    }
    /* Mode toggle — row above the input bar */
    .st-key-chat_mode_row {
        margin-bottom: 4px !important;
        padding: 0 8px !important;
    }
    .st-key-chat_mode_row .st-key-chat_mode_btn button {
        height: 28px !important;
        min-height: 28px !important;
        border-radius: 6px !important;
        font-size: 12px !important;
        font-weight: 500 !important;
        padding: 0 10px !important;
        white-space: nowrap !important;
        box-shadow: none !important;
        line-height: 1 !important;
    }
    .st-key-chat_mode_row .st-key-chat_mode_btn button[kind="secondary"] {
        border: 1px solid #d1d5db !important;
        background: #f3f4f6 !important;
        color: #6b7280 !important;
    }
    .st-key-chat_mode_row .st-key-chat_mode_btn button[kind="secondary"]:hover {
        background: #e5e7eb !important;
        border-color: #9ca3af !important;
        color: #374151 !important;
    }
    .st-key-chat_mode_row .st-key-chat_mode_btn button[kind="primary"] {
        border: none !important;
        background: #10a37f !important;
        color: #ffffff !important;
        font-weight: 600 !important;
    }
    .st-key-chat_mode_row .st-key-chat_mode_btn button[kind="primary"]:hover {
        background: #0d8a6a !important;
    }

    .st-key-chat_compose_row .st-key-open_upload_dialog_btn,
    .st-key-chat_compose_shell .st-key-open_upload_dialog_btn {
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        width: 40px !important;
        min-width: 40px !important;
        max-width: 40px !important;
        flex: 0 0 40px !important;
    }
    .st-key-chat_compose_row .st-key-open_upload_dialog_btn button,
    .st-key-chat_compose_shell .st-key-open_upload_dialog_btn button {
        width: 36px !important;
        min-width: 36px !important;
        height: 36px !important;
        min-height: 36px !important;
        padding: 0 !important;
        border-radius: 8px !important;
        border: 1px solid #d1d5db !important;
        background: #f3f4f6 !important;
        color: #6b7280 !important;
        font-size: 18px !important;
        font-weight: 400 !important;
        line-height: 1 !important;
        box-shadow: none !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    .st-key-chat_compose_row .st-key-open_upload_dialog_btn button:hover,
    .st-key-chat_compose_shell .st-key-open_upload_dialog_btn button:hover {
        background: #e5e7eb !important;
        border-color: #9ca3af !important;
        color: #374151 !important;
    }
    .st-key-chat_compose_row .stForm,
    .st-key-chat_compose_shell .stForm {
        margin: 0 !important;
    }
    .st-key-chat_compose_row .stTextInput > div > div > input,
    .st-key-chat_compose_shell .stTextInput > div > div > input {
        height: 36px !important;
        min-height: 36px !important;
        border: 1px solid #e5e7eb !important;
        background: #ffffff !important;
        box-shadow: none !important;
        padding: 0 12px !important;
        border-radius: 8px !important;
        font-size: 14px !important;
    }
    .st-key-chat_compose_shell .stTextInput > div > div > input:focus {
        border-color: #10a37f !important;
        box-shadow: 0 0 0 2px rgba(16, 163, 127, 0.1) !important;
    }
    .st-key-chat_compose_row .stFormSubmitButton > button,
    .st-key-chat_compose_shell .stFormSubmitButton > button {
        height: 36px !important;
        min-height: 36px !important;
        border-radius: 8px !important;
        font-size: 14px !important;
        padding: 0 16px !important;
        background: #10a37f !important;
        border: none !important;
        color: #ffffff !important;
        font-weight: 500 !important;
    }
    .st-key-chat_compose_row .stFormSubmitButton > button:hover,
    .st-key-chat_compose_shell .stFormSubmitButton > button:hover {
        background: #0d8a6a !important;
    }
    .chat-upload-chip {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        max-width: 160px;
        width: 160px;
        height: 20px;
        padding: 0 8px;
        border-radius: 999px;
        background: #f1f5f9;
        border: 1px solid #d8dee6;
        color: #475569;
        font-size: 11px;
        line-height: 1;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        margin: 0;
    }
    .chat-upload-chip-name {
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .chat-upload-chip-x {
        color: #64748b;
        font-weight: 700;
        font-size: 12px;
    }
    .st-key-chat_compose_shell .st-key-remove_plant_img {
        margin: -28px 0 0 0 !important;
        width: 160px !important;
        min-width: 160px !important;
        max-width: 160px !important;
    }
    .st-key-chat_compose_shell .st-key-remove_plant_img button {
        width: 160px !important;
        min-width: 160px !important;
        height: 20px !important;
        min-height: 20px !important;
        opacity: 0 !important;
        padding: 0 !important;
        margin: 0 !important;
        border: 0 !important;
        background: transparent !important;
        box-shadow: none !important;
    }
    .chat-input-preview {
        margin-bottom: 10px;
    }
    .chat-input-preview img {
        max-width: 120px;
        max-height: 120px;
        border-radius: 8px;
        object-fit: cover;
    }
    .chat-bubble-user img {
        max-width: 180px;
        max-height: 180px;
        border-radius: 8px;
        margin-bottom: 8px;
        display: block;
    }

    /* Hide the anchor div completely so no empty/circle area shows; keep in DOM for sidebar CSS targeting */
    .chat-sidebar-anchor {
        display: none !important;
        height: 0 !important;
        min-height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
        border: none !important;
        visibility: hidden !important;
    }
    .chat-sidebar-pulse-flag {
        display: none !important;
        height: 0 !important;
        min-height: 0 !important;
        margin: 0 !important;
        padding: 0 !important;
        overflow: hidden !important;
        border: none !important;
        visibility: hidden !important;
    }
    /* Collapse only the block that contains the anchor (no display:none - that was hiding whole sidebar) */
    div:has(> .chat-sidebar-anchor) {
        min-height: 0 !important;
        padding: 0 !important;
        margin: 0 !important;
        border: none !important;
        box-shadow: none !important;
    }
    /* Remove the 5 stacked circles: strip borders from chat-tab layout chain (vertical block, horizontal block, both columns) */
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor)),
    div[data-testid="stVerticalBlock"]:has(> div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor)) > div,
    div[data-testid="stHorizontalBlock"]:has(> div:first-child:has(.chat-sidebar-anchor)),
    div[data-testid="stHorizontalBlock"]:has(> div:first-child:has(.chat-sidebar-anchor)) > div {
        border: none !important;
        box-shadow: none !important;
        outline: none !important;
        border-radius: 0 !important;
    }
    /* Chat tab row: both columns same height (sidebar = chat window length) */
    div[data-testid="stHorizontalBlock"]:has(> div:first-child:has(.chat-sidebar-anchor)) {
        align-items: stretch !important;
    }
    div[data-testid="stHorizontalBlock"]:has(> div:first-child:has(.chat-sidebar-anchor)) > div {
        min-height: 100% !important;
    }
    /* Sidebar column: flex so chat list can fill remaining space */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) {
        display: flex !important;
        flex-direction: column !important;
        min-height: 0 !important;
    }
    /* Chat list scrollable block: grow to fill (last block in sidebar = container) */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) > div:last-of-type {
        flex: 1 1 0 !important;
        min-height: 0 !important;
        overflow: visible !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) > div:last-of-type > div {
        height: 100% !important;
        min-height: 0 !important;
    }
    /* Simple line between search and YOUR CHATS - tight margin to pull chat list up */
    .chat-sidebar-divider {
        border: none !important;
        border-top: 1px solid #e5e5e5 !important;
        margin: 0 0 2px 0 !important;
    }
    div:has(> .chat-sidebar-divider) {
        border: none !important;
        box-shadow: none !important;
        background: transparent !important;
        min-height: 0 !important;
        padding: 0 !important;
    }
    div:has(> .chat-sidebar-divider) + div {
        margin-top: -8px !important;
        padding-top: 0 !important;
    }
    /* ChatGPT-like light sidebar (chat tab only) */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor),
    div:has(.chat-sidebar-anchor) > div:first-child:has(.chat-sidebar-anchor) {
        background: #f7f7f8;
        padding: 0 12px 10px;
        border-right: none !important;
        box-shadow: none !important;
        border-radius: 0 !important;
    }
    /* Chat column: 16px left padding, minimal top padding to pull "New chat" title up */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div {
        padding-left: 16px !important;
        padding-top: 60px !important;
    }
    /* Caption (New chat / session title): no extra top space */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div [data-testid="stCaptionContainer"],
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div > div:first-child {
        margin-top: 0 !important;
        padding-top: 0 !important;
    }
    /* Strip circles above New chat: anchor block and its ancestor wrappers (2 levels) */
    div:has(> div:has(> .chat-sidebar-anchor)) {
        min-height: 0 !important;
        padding: 0 !important;
        margin: 0 !important;
        border: none !important;
        box-shadow: none !important;
        border-radius: 0 !important;
    }
    /* Session list buttons (ChatGPT-like light list) */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_btn_"],
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_btn_"],
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"],
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] {
        margin: 0 !important;
        padding: 0 !important;
        height: 38px !important;
        display: flex !important;
        align-items: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has([class*="st-key-session_menu_btn_"]),
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) div[data-testid="stHorizontalBlock"]:has([class*="st-key-session_menu_btn_"]) {
        overflow: visible !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) div[data-testid="column"]:has([class*="st-key-session_menu_btn_"]),
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) div[data-testid="column"]:has([class*="st-key-session_menu_btn_"]) {
        position: relative !important;
        overflow: visible !important;
        min-height: 38px !important;
        flex: 0 0 auto !important;
        width: auto !important;
        min-width: 36px !important;
        max-width: 40px !important;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .stButton > button,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stButton > button {
        width: 100% !important;
        border: 1px solid transparent !important;
        border-radius: 10px !important;
        height: 38px !important;
        min-height: 38px !important;
        padding: 0 10px !important;
        font-size: 13px !important;
        font-weight: 500 !important;
        background: transparent !important;
        color: #2d3748 !important;
        box-shadow: none !important;
        box-sizing: border-box !important;
        display: flex !important;
        align-items: center !important;
        justify-content: flex-start !important;
        text-align: left !important;
        line-height: 1.2 !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        white-space: nowrap !important;
    }
    /* Session name button - ensure text truncates properly */
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_btn_"] .stButton > button,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_btn_"] .stButton > button {
        max-width: 100% !important;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_btn_"] .stButton > button p,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_btn_"] .stButton > button p {
        overflow: hidden !important;
        text-overflow: ellipsis !important;
        white-space: nowrap !important;
        max-width: 100% !important;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .stButton > button:hover,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stButton > button:hover {
        background: #eceff3 !important;
        border-color: #e1e5ea !important;
    }
    /* + New chat: fixed spacing so it does not move when the first session row appears */
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .st-key-new_chat_btn,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .st-key-new_chat_btn {
        margin-top: 10px !important;
        margin-bottom: 0 !important;
        position: static !important;
        top: auto !important;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .st-key-new_chat_btn button,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .st-key-new_chat_btn button {
        justify-content: flex-start !important;
        text-align: left !important;
        font-weight: 600 !important;
        border-radius: 10px !important;
        background: #eceff3 !important;
        border: 1px solid #d8dee6 !important;
        color: #334155 !important;
        transform: none !important;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .st-key-new_chat_btn button:hover,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .st-key-new_chat_btn button:hover {
        background: #e4e8ee !important;
        border-color: #cfd6df !important;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .stButton > button[kind="primary"],
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stButton > button[kind="primary"] {
        background: #ffffff !important;
        color: #0f5132 !important;
        border: 2px solid #10a37f !important;
        box-shadow: 0 2px 8px rgba(16, 163, 127, 0.10) !important;
        transition: border-color 140ms ease, background-color 140ms ease, box-shadow 140ms ease;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .stButton > button[kind="primary"]:hover,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stButton > button[kind="primary"]:hover {
        background: #f4fffa !important;
        color: #0f5132 !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor):has(.chat-sidebar-pulse-flag.active) .stButton > button[kind="primary"],
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor):has(.chat-sidebar-pulse-flag.active) .stButton > button[kind="primary"] {
        animation-name: session-selected-pulse !important;
        animation-duration: 1.2s !important;
        animation-timing-function: cubic-bezier(0.4, 0.0, 0.2, 1) !important;
        animation-iteration-count: 3 !important;
        animation-fill-mode: both !important;
        will-change: filter !important;
    }
    /* Robust fallback selectors for sidebar alignment in Streamlit nested blocks */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stButton > button,
    div:has(.chat-sidebar-anchor) .stButton > button {
        justify-content: flex-start !important;
        text-align: left !important;
        padding-left: 12px !important;
        margin-left: 0 !important;
    }
    /* Session-row menu trigger: normal square button, no popover chrome */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"],
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] {
        margin: 0 !important;
        padding: 0 !important;
        height: 38px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    div[data-testid="stHorizontalBlock"]:has([class*="st-key-session_menu_btn_"]),
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) div[data-testid="stHorizontalBlock"]:has([class*="st-key-session_menu_btn_"]) {
        overflow: visible !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) div[data-testid="column"]:has([class*="st-key-session_delete_btn_"]),
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) div[data-testid="column"]:has([class*="st-key-session_delete_btn_"]) {
        position: relative !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        min-height: 38px !important;
        overflow: visible !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button,
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button {
        width: 32px !important;
        min-width: 32px !important;
        height: 38px !important;
        min-height: 42px !important;
        padding: 0 !important;
        margin: 0 !important;
        border-radius: 10px !important;
        border: 1px solid transparent !important;
        background: transparent !important;
        color: #64748b !important;
        font-size: 22px !important;
        font-weight: 700 !important;
        line-height: 1 !important;
        justify-content: center !important;
        text-align: center !important;
        box-shadow: none !important;
        align-self: center !important;
        padding-left: 0 !important;
        margin-left: 0 !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button p,
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button p {
        margin: 0 !important;
        color: #64748b !important;
        font-size: 22px !important;
        font-weight: 700 !important;
        line-height: 1 !important;
        text-align: center !important;
        writing-mode: horizontal-tb !important;
        white-space: nowrap !important;
        transform: translateY(-1px) !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button:hover,
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button:hover {
        background: #eceff3 !important;
        border-color: #e1e5ea !important;
        color: #334155 !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button:hover p,
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_menu_btn_"] button:hover p {
        color: #334155 !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_delete_btn_"],
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_delete_btn_"] {
        position: absolute !important;
        top: 46px !important;
        right: 0 !important;
        width: 104px !important;
        z-index: 1002 !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_delete_btn_"] button,
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_delete_btn_"] button {
        width: 100% !important;
        min-height: 34px !important;
        padding: 6px 8px !important;
        margin: 0 !important;
        border-radius: 10px !important;
        border: 1px solid #fecaca !important;
        background: #fff5f5 !important;
        color: #b91c1c !important;
        font-size: 12px !important;
        font-weight: 600 !important;
        box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08) !important;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) [class*="st-key-session_delete_btn_"] button:hover,
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) [class*="st-key-session_delete_btn_"] button:hover {
        background: #fee2e2 !important;
        border-color: #fca5a5 !important;
        color: #991b1b !important;
    }
    @keyframes session-selected-pulse {
        0% {
            filter: drop-shadow(0 0 0 rgba(16, 163, 127, 0));
        }
        35% {
            filter: drop-shadow(0 0 1px rgba(16, 163, 127, 0.20)) drop-shadow(0 0 6px rgba(16, 163, 127, 0.22));
        }
        65% {
            filter: drop-shadow(0 0 1px rgba(16, 163, 127, 0.14)) drop-shadow(0 0 4px rgba(16, 163, 127, 0.18));
        }
        100% {
            filter: drop-shadow(0 0 0 rgba(16, 163, 127, 0));
        }
    }
    .chat-sidebar-wrap {
        background: #f7f7f8;
        border-radius: 12px;
        padding: 12px 8px;
        min-height: 400px;
        display: flex;
        flex-direction: column;
    }
    .chat-sidebar-header {
        padding: 4px 8px 12px;
        border-bottom: 1px solid #e5e5e5;
        margin-bottom: 12px;
    }
    .chat-sidebar-new {
        display: flex;
        align-items: center;
        gap: 10px;
        padding: 10px 12px;
        border-radius: 8px;
        font-size: 14px;
        color: #343541;
        cursor: pointer;
        margin-bottom: 4px;
    }
    .chat-sidebar-new:hover {
        background: #e5e5e5;
    }
    .chat-sidebar-section {
        font-size: 12px;
        font-weight: 600;
        color: #8e8ea0;
        padding: 2px 12px 2px;
        margin-top: 0 !important;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    .chat-sidebar-item {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 10px 12px;
        border-radius: 8px;
        font-size: 14px;
        color: #343541;
        cursor: pointer;
        margin-bottom: 2px;
    }
    .chat-sidebar-item:hover {
        background: #e5e5e5;
    }
    .chat-sidebar-item.active {
        background: #ececec;
    }
    .chat-sidebar-user {
        margin-top: auto;
        padding: 12px;
        border-top: 1px solid #e5e5e5;
        display: flex;
        align-items: center;
        gap: 10px;
        font-size: 14px;
        color: #343541;
    }
    .chat-sidebar-avatar {
        width: 32px;
        height: 32px;
        border-radius: 50%;
        background: #10a37f;
        color: white;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 600;
        font-size: 13px;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stTextInput > div > div > input {
        background: transparent;
        border: 1px solid #e5e5e5;
        border-radius: 8px;
        font-size: 14px;
        padding: 8px 12px;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stTextInput > div > div > input:focus {
        border-color: #10a37f;
        box-shadow: 0 0 0 1px #10a37f;
    }
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .stTextInput {
        margin-bottom: 2px !important;
    }
    /* Remove outer nested circles around main chat window (second column and its wrappers) */
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div > div,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div > div > div,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div > div > div > div,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) + div > div > div > div > div {
        border: none !important;
        border-left: none !important;
        border-right: none !important;
        box-shadow: none !important;
        outline: none !important;
        border-radius: 0 !important;
    }
    /* Remove any remaining vertical separator lines in chat tab layout (middle + far-right wrappers) */
    div[data-testid="stHorizontalBlock"]:has(> div:first-child:has(.chat-sidebar-anchor)),
    div[data-testid="stHorizontalBlock"]:has(> div:first-child:has(.chat-sidebar-anchor)) > div {
        border-left: none !important;
        border-right: none !important;
        box-shadow: none !important;
    }
    .chat-session-title {
        font-size: 16px;
        line-height: 1.25;
        color: #4b5563;
        margin: 0 0 8px 0;
        font-weight: 500;
    }
    .chat-session-title strong {
        color: #1f2937;
        font-weight: 600;
    }
    /* Chat window: remove Streamlit's default white boxed panel */
    .st-key-chat_window {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        border-radius: 0 !important;
        padding: 0 !important;
    }
    .st-key-chat_window > div {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        border-radius: 0 !important;
    }
    /* Chat sessions list: blend with sidebar */
    .st-key-chat_sessions_list {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        border-radius: 8px !important;
        padding: 0 !important;
    }
    .st-key-chat_sessions_list > div {
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
    }
    /* Hidden trigger button used for instant sidebar search reruns */
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .st-key-chat_search_live_trigger,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .st-key-chat_search_live_trigger {
        position: absolute !important;
        width: 1px !important;
        height: 1px !important;
        overflow: hidden !important;
        opacity: 0 !important;
        pointer-events: none !important;
        margin: 0 !important;
        padding: 0 !important;
        border: 0 !important;
    }
    div[data-testid="stVerticalBlock"]:has(.chat-sidebar-anchor) .st-key-chat_search_live_trigger button,
    div[data-testid="stHorizontalBlock"] > div:first-child:has(.chat-sidebar-anchor) .st-key-chat_search_live_trigger button {
        width: 1px !important;
        min-width: 1px !important;
        height: 1px !important;
        min-height: 1px !important;
        padding: 0 !important;
        margin: 0 !important;
        border: 0 !important;
    }

    /* ═══════════════════════════════════════════════════════════════════════════
       COMPARISON TAB - Clean White Theme with Red/Green Cities
       ═══════════════════════════════════════════════════════════════════════════ */
    
    .compare-container {
        background: #ffffff;
        border-radius: 24px;
        padding: 28px 32px;
        margin: -0.5rem 0 0;
        border: 1px solid #e5e7eb;
    }
    
    .compare-header {
        margin-bottom: 24px;
    }
    
    .compare-title {
        font-size: 26px;
        font-weight: 700;
        color: #1f2937;
        margin: 0 0 6px 0;
        letter-spacing: -0.3px;
    }
    
    .compare-subtitle {
        font-size: 14px;
        color: #6b7280;
        margin: 0;
    }
    
    /* Selection Labels */
    .compare-selector-label {
        font-size: 12px;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.8px;
        color: #6b7280;
        margin-bottom: 6px;
    }
    
    /* Main Chart Card */
    .compare-chart-card {
        background: #fafbfc;
        border: 1px solid #e5e7eb;
        border-radius: 18px;
        padding: 20px 24px;
        margin-bottom: 20px;
    }
    
    .compare-chart-header {
        display: flex;
        align-items: center;
        justify-content: space-between;
        margin-bottom: 16px;
    }
    
    .compare-chart-title {
        font-size: 16px;
        font-weight: 600;
        color: #374151;
    }
    
    .compare-chart-legend {
        display: flex;
        gap: 20px;
    }
    
    .compare-legend-item {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 13px;
        color: #6b7280;
        font-weight: 500;
    }
    
    .compare-legend-dot {
        width: 12px;
        height: 12px;
        border-radius: 50%;
    }
    
    .compare-legend-dot.city1 {
        background: #14b8a6;
    }
    
    .compare-legend-dot.city2 {
        background: #f97316;
    }
    
    /* Modern Chart Card - Revenue Style */
    .compare-chart-card-modern {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 16px;
        padding: 24px 28px 0 28px;
        margin-bottom: 0;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    
    .compare-chart-header-modern {
        display: flex;
        justify-content: space-between;
        align-items: flex-start;
        margin-bottom: 20px;
    }
    
    .compare-chart-info {
        display: flex;
        flex-direction: column;
        gap: 6px;
    }
    
    .compare-chart-label {
        font-size: 14px;
        color: #6b7280;
        font-weight: 500;
    }
    
    .compare-chart-values {
        display: flex;
        align-items: baseline;
        gap: 6px;
    }
    
    .compare-value-primary {
        font-size: 36px;
        font-weight: 700;
        color: #14b8a6;
        letter-spacing: -1px;
    }
    
    .compare-value-secondary {
        font-size: 36px;
        font-weight: 700;
        color: #f97316;
        letter-spacing: -1px;
    }
    
    .compare-value-unit {
        font-size: 16px;
        color: #9ca3af;
        font-weight: 500;
    }
    
    .compare-value-vs {
        font-size: 14px;
        color: #d1d5db;
        font-weight: 500;
        margin: 0 8px;
    }
    
    .compare-chart-change {
        display: flex;
        align-items: center;
        gap: 8px;
    }
    
    .change-badge {
        font-size: 13px;
        font-weight: 600;
        padding: 2px 8px;
        border-radius: 4px;
    }
    
    .change-badge.positive {
        color: #059669;
        background: #ecfdf5;
    }
    
    .change-badge.negative {
        color: #dc2626;
        background: #fef2f2;
    }
    
    .compare-period {
        font-size: 13px;
        color: #9ca3af;
    }
    
    .compare-chart-legend-modern {
        display: flex;
        gap: 16px;
        padding: 8px 14px;
        background: #f9fafb;
        border-radius: 8px;
        border: 1px solid #f3f4f6;
    }
    
    .compare-legend-item-modern {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 13px;
        color: #374151;
        font-weight: 500;
    }
    
    .legend-color {
        width: 10px;
        height: 10px;
        border-radius: 50%;
    }
    
    .legend-color.city1 {
        background: #14b8a6;
    }
    
    .legend-color.city2 {
        background: #f97316;
    }
    
    /* Stats Cards Grid */
    .compare-stats-grid {
        display: grid;
        grid-template-columns: repeat(2, 1fr);
        gap: 20px;
    }
    
    .compare-stat-card {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 18px;
        padding: 22px 24px;
        position: relative;
        overflow: hidden;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    
    .compare-stat-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 12px rgba(0,0,0,0.08);
    }
    
    .compare-stat-card::before {
        content: '';
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        height: 4px;
    }
    
    .compare-stat-card.city1::before {
        background: linear-gradient(90deg, #14b8a6, #22c55e);
    }
    
    .compare-stat-card.city2::before {
        background: linear-gradient(90deg, #f97316, #ef4444);
    }
    
    .compare-stat-city {
        font-size: 14px;
        font-weight: 600;
        color: #6b7280;
        margin-bottom: 12px;
        display: flex;
        align-items: center;
        gap: 10px;
    }
    
    .compare-stat-city .city-icon {
        width: 28px;
        height: 28px;
        border-radius: 8px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 14px;
    }
    
    .compare-stat-card.city1 .city-icon {
        background: #dcfce7;
        color: #16a34a;
    }
    
    .compare-stat-card.city2 .city-icon {
        background: #fee2e2;
        color: #f97316;
    }
    
    .compare-stat-value {
        font-size: 44px;
        font-weight: 700;
        color: #1f2937;
        line-height: 1.1;
        margin-bottom: 4px;
    }
    
    .compare-stat-card.city1 .compare-stat-value {
        color: #14b8a6;
    }
    
    .compare-stat-card.city2 .compare-stat-value {
        color: #f97316;
    }
    
    .compare-stat-unit {
        font-size: 18px;
        font-weight: 500;
        color: #9ca3af;
        margin-left: 4px;
    }
    
    .compare-stat-label {
        font-size: 13px;
        color: #9ca3af;
        margin-bottom: 12px;
    }
    
    .compare-stat-trend {
        display: inline-flex;
        align-items: center;
        gap: 4px;
        font-size: 12px;
        font-weight: 600;
        padding: 5px 12px;
        border-radius: 20px;
    }
    
    .compare-stat-trend.better {
        background: #dcfce7;
        color: #16a34a;
    }
    
    .compare-stat-trend.worse {
        background: #fee2e2;
        color: #dc2626;
    }
    
    /* Comparison Insight Card */
    .compare-insight-card {
        background: linear-gradient(135deg, #f0fdf4 0%, #fef2f2 100%);
        border: 1px solid #e5e7eb;
        border-radius: 16px;
        padding: 18px 22px;
        margin-top: 20px;
        display: flex;
        align-items: flex-start;
        gap: 14px;
    }
    
    .compare-insight-icon {
        width: 38px;
        height: 38px;
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 18px;
        flex-shrink: 0;
    }
    
    .compare-insight-content {
        flex: 1;
    }
    
    .compare-insight-title {
        font-size: 13px;
        font-weight: 700;
        color: #374151;
        margin-bottom: 4px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    
    .compare-insight-text {
        font-size: 14px;
        color: #4b5563;
        line-height: 1.5;
    }
    
    /* Warning card for same city selection */
    .compare-warning-card {
        background: #fef3c7;
        border: 1px solid #fcd34d;
        border-radius: 14px;
        padding: 16px 20px;
        display: flex;
        align-items: center;
        gap: 14px;
        color: #92400e;
    }
    
    .compare-warning-icon {
        font-size: 22px;
    }
    
    .compare-warning-text {
        font-size: 14px;
        font-weight: 500;
    }
</style>
"""
