import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import plotly.express as px
import yfinance as yf
import time

st.set_page_config(page_title="Phân tích Dòng Tiền", layout="wide")

st.markdown("""
<style>
.main-header {font-size: 2.5rem; font-weight: bold; color: #1f77b4; text-align: center; margin-bottom: 2rem;}
.metric-card {background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 1rem; border-radius: 10px; color: white; margin: 0.5rem 0;}
</style>
""", unsafe_allow_html=True)

st.markdown('<h1 class="main-header">📊 Phân Tích Dòng Tiền - Yahoo Finance</h1>', unsafe_allow_html=True)

SECTORS_STOCKS = {
    'Ngân hàng': ['VCB', 'TCB', 'MBB', 'VPB', 'CTG', 'BID', 'ACB'],
    'Chứng khoán': ['SSI', 'VND', 'HCM', 'VCI', 'FTS'],
    'Bất động sản': ['VHM', 'NVL', 'KDH', 'DXG', 'PDR'],
    'Thép': ['HPG', 'HSG', 'NKG', 'TLH'],
    'Dầu khí': ['GAS', 'PLX', 'PVS', 'PVD'],
    'Bán lẻ': ['MWG', 'FRT', 'PNJ', 'DGW'],
    'Công nghệ': ['FPT', 'CMG', 'VGI'],
}


@st.cache_data(ttl=1800, show_spinner=False)
def get_yahoo_data(symbol, days=30):
    """Lấy dữ liệu từ Yahoo Finance - VN stocks có đuôi .VN"""
    try:
        # Thêm đuôi .VN cho cổ phiếu Việt Nam
        ticker = f"{symbol}.VN"

        # Tải dữ liệu
        stock = yf.Ticker(ticker)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days + 10)  # Lấy thêm để đảm bảo đủ dữ liệu

        df = stock.history(start=start_date, end=end_date, interval='1d')

        if df is not None and not df.empty and len(df) > 0:
            # Đổi tên cột
            df = df.rename(columns={
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Volume': 'volume'
            })

            # Chọn cột cần thiết
            df = df[['open', 'high', 'low', 'close', 'volume']]

            # Reset index để có cột date
            df = df.reset_index()
            df = df.rename(columns={'Date': 'date'})
            df = df.set_index('date')

            return symbol, df

        return symbol, None

    except Exception as e:
        print(f"Lỗi Yahoo {symbol}: {str(e)}")
        return symbol, None


def process_data(symbol, df):
    if df is None or df.empty or 'close' not in df.columns or 'volume' not in df.columns:
        return None
    try:
        df['money_flow'] = df['close'] * df['volume']
        df['price_change'] = df['close'].diff()
        money_in = df[df['price_change'] > 0]['money_flow'].sum() / 1e9
        money_out = df[df['price_change'] < 0]['money_flow'].sum() / 1e9
        net_flow = money_in - money_out
        price_chg = ((df['close'].iloc[-1] - df['close'].iloc[0]) / df['close'].iloc[0] * 100)

        score = 50
        if price_chg > 10:
            score += 25
        elif price_chg > 5:
            score += 20
        elif price_chg > 0:
            score += 10

        avg_vol = df['volume'].mean()
        recent_vol = df['volume'].iloc[-5:].mean()
        if recent_vol > avg_vol * 1.5:
            score += 20
        elif recent_vol > avg_vol * 1.2:
            score += 15

        if len(df) > 14:
            delta = df['close'].diff()
            gain = delta.where(delta > 0, 0).rolling(14).mean()
            loss = -delta.where(delta < 0, 0).rolling(14).mean()
            rsi = 100 - (100 / (1 + gain / loss)).iloc[-1]
            if 40 < rsi < 60:
                score += 15
            elif 30 < rsi < 70:
                score += 10

        if len(df) > 20 and df['close'].iloc[-1] > df['close'].rolling(20).mean().iloc[-1]: score += 5

        return {
            'symbol': symbol,
            'money_in': money_in,
            'money_out': money_out,
            'net_flow': net_flow,
            'price_change_pct': price_chg,
            'score': min(score, 100),
            'latest_price': df['close'].iloc[-1],
            'avg_volume': avg_vol,
            'volume_growth': ((recent_vol - avg_vol) / avg_vol * 100) if avg_vol > 0 else 0
        }
    except Exception as e:
        print(f"Lỗi xử lý {symbol}: {str(e)}")
        return None


def analyze_stocks(sectors_dict, days=30):
    all_symbols = []
    symbol_to_sector = {}
    for sector, stocks in sectors_dict.items():
        for symbol in stocks:
            all_symbols.append(symbol)
            symbol_to_sector[symbol] = sector

    progress = st.progress(0)
    status = st.empty()
    results = {}
    success = 0
    fail = 0
    failed_list = []

    for idx, symbol in enumerate(all_symbols):
        status.text(f"⏳ {symbol} ({idx + 1}/{len(all_symbols)}) | ✅ {success} | ❌ {fail}")
        result = get_yahoo_data(symbol, days)
        results[result[0]] = result[1]
        if result[1] is not None:
            success += 1
        else:
            fail += 1
            failed_list.append(symbol)
        progress.progress((idx + 1) / len(all_symbols))
        time.sleep(0.3)  # Delay nhẹ

    progress.empty()
    status.empty()

    if fail > 0:
        st.warning(f"⚠️ Không tải được {fail} mã: {', '.join(failed_list[:5])}{'...' if len(failed_list) > 5 else ''}")

    if success == 0:
        st.error("❌ Không có dữ liệu. Kiểm tra:\n- Kết nối mạng\n- Yahoo Finance có thể bị chặn\n- Thử cài VPN")
        return pd.DataFrame(), pd.DataFrame()

    stock_data = []
    sector_data = {}

    for symbol, df in results.items():
        data = process_data(symbol, df)
        if data:
            stock_data.append(data)
            sector = symbol_to_sector[symbol]
            if sector not in sector_data:
                sector_data[sector] = {'money_in': 0, 'money_out': 0, 'net_flow': 0, 'count': 0}
            sector_data[sector]['money_in'] += data['money_in']
            sector_data[sector]['money_out'] += data['money_out']
            sector_data[sector]['net_flow'] += data['net_flow']
            sector_data[sector]['count'] += 1

    sector_list = [{'Ngành': s, 'Dòng tiền vào (tỷ)': d['money_in'], 'Dòng tiền ra (tỷ)': d['money_out'],
                    'Dòng tiền ròng (tỷ)': d['net_flow'], 'Số CP': d['count']}
                   for s, d in sector_data.items() if d['count'] > 0]

    df_sectors = pd.DataFrame(sector_list).sort_values('Dòng tiền ròng (tỷ)',
                                                       ascending=False) if sector_list else pd.DataFrame()
    df_stocks = pd.DataFrame(stock_data) if stock_data else pd.DataFrame()

    return df_sectors, df_stocks


with st.sidebar:
    st.header("⚙️ Cài đặt")
    st.success("📊 **Yahoo Finance**\n• Miễn phí 100%\n• Dữ liệu toàn cầu\n• Định dạng: {MÃ}.VN")

    days = {"10 ngày": 10, "20 ngày": 20, "30 ngày": 30, "60 ngày": 60}[
        st.selectbox("Khoảng thời gian", ["10 ngày", "20 ngày", "30 ngày", "60 ngày"])
    ]
    min_score = st.slider("Điểm tối thiểu", 50, 95, 70)

    st.markdown("---")
    if st.button("🔄 Làm mới", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    st.markdown("---")
    st.info("""
    **💡 Lưu ý Yahoo Finance:**
    - Cổ phiếu VN: {MÃ}.VN
    - VD: VCB.VN, TCB.VN
    - Dữ liệu miễn phí
    - Có thể chậm hơn 15-20 phút
    """)

    with st.expander("📖 Cách tính điểm"):
        st.markdown("""
        **Điểm (0-100):**
        - Tăng giá >10%: +25đ
        - KL tăng >50%: +20đ
        - RSI 40-60: +15đ
        - Giá trên MA20: +5đ

        **Đánh giá:**
        - 90-100: ⭐⭐⭐⭐⭐
        - 75-89: ⭐⭐⭐⭐
        - 60-74: ⭐⭐⭐
        """)

tab1, tab2, tab3 = st.tabs(["📈 Tổng quan", "🎯 Top Picks", "📊 Chi tiết"])

with tab1:
    st.subheader("📊 Phân Tích Dòng Tiền Theo Ngành")

    col1, col2 = st.columns([3, 1])
    col1.info(f"📅 Phân tích {days} ngày | 📊 Nguồn: Yahoo Finance")
    if col2.button("🚀 BẮT ĐẦU", type="primary", use_container_width=True):
        start = datetime.now()
        with st.spinner("⏳ Đang tải từ Yahoo Finance..."):
            df_sec, df_stk = analyze_stocks(SECTORS_STOCKS, days)
        if not df_sec.empty:
            duration = (datetime.now() - start).total_seconds()
            st.success(f"✅ Hoàn thành trong {duration:.1f}s! Phân tích {len(df_stk)} mã.")
            st.session_state['df_sectors'] = df_sec
            st.session_state['df_stocks'] = df_stk
            st.rerun()

    if 'df_sectors' in st.session_state:
        df = st.session_state['df_sectors']

        c1, c2, c3, c4 = st.columns(4)
        tin = df['Dòng tiền vào (tỷ)'].sum()
        tout = df['Dòng tiền ra (tỷ)'].sum()
        net = df['Dòng tiền ròng (tỷ)'].sum()

        c1.metric("💰 Dòng vào", f"{tin:,.0f} tỷ")
        c2.metric("💸 Dòng ra", f"{tout:,.0f} tỷ")
        c3.metric("📊 Dòng ròng", f"{net:,.0f} tỷ", f"{net / tin * 100:.1f}%" if tin > 0 else "0%")
        c4.metric("🏢 Số ngành", len(df))

        st.markdown("---")

        col1, col2 = st.columns(2)
        with col1:
            fig = px.bar(df, x='Ngành', y='Dòng tiền ròng (tỷ)', title='Dòng Tiền Ròng Theo Ngành',
                         color='Dòng tiền ròng (tỷ)', color_continuous_scale='RdYlGn', text='Dòng tiền ròng (tỷ)')
            fig.update_traces(texttemplate='%{text:.0f}', textposition='outside')
            fig.update_layout(xaxis_tickangle=-45, height=400)
            st.plotly_chart(fig, use_container_width=True)

        with col2:
            fig = px.pie(df, values='Dòng tiền vào (tỷ)', names='Ngành', title='Phân Bổ Dòng Tiền', hole=0.4)
            fig.update_traces(textposition='inside', textinfo='percent+label')
            fig.update_layout(height=400)
            st.plotly_chart(fig, use_container_width=True)

        st.markdown("### 📋 Bảng Chi Tiết")
        st.dataframe(df.style.format({'Dòng tiền vào (tỷ)': '{:,.0f}', 'Dòng tiền ra (tỷ)': '{:,.0f}',
                                      'Dòng tiền ròng (tỷ)': '{:,.0f}'})
                     .background_gradient(subset=['Dòng tiền ròng (tỷ)'], cmap='RdYlGn'),
                     use_container_width=True, height=350)
    else:
        st.info("👆 Nhấn 'BẮT ĐẦU' để phân tích")

with tab2:
    st.subheader("🎯 Cổ Phiếu Tiềm Năng")

    if 'df_stocks' in st.session_state and 'df_sectors' in st.session_state:
        df_stk = st.session_state['df_stocks']
        df_sec = st.session_state['df_sectors']

        top_sec = df_sec.head(3)['Ngành'].tolist()
        df_filt = df_stk[(df_stk['symbol'].apply(lambda x: any(x in SECTORS_STOCKS[s] for s in top_sec))) &
                         (df_stk['score'] >= min_score)].copy()


        def get_sec(s):
            for sec, stks in SECTORS_STOCKS.items():
                if s in stks: return sec
            return ''


        df_filt['Ngành'] = df_filt['symbol'].apply(get_sec)
        df_filt = df_filt.sort_values('score', ascending=False)

        if not df_filt.empty:
            st.markdown("### 🌟 Top 3 Cổ Phiếu Hot")

            cols = st.columns(3)
            for idx, (_, row) in enumerate(df_filt.head(3).iterrows()):
                with cols[idx]:
                    trend = "🟢" if row['price_change_pct'] > 0 else "🔴"
                    rank = ["🥇", "🥈", "🥉"][idx]
                    st.markdown(f"""
                    <div class="metric-card">
                        <h2 style="margin:0">{rank} {trend} {row['symbol']}</h2>
                        <p style="margin:5px 0">{row['Ngành']}</p>
                        <h3 style="margin:5px 0">⭐ {int(row['score'])}/100</h3>
                        <p style="margin:3px 0">💰 {row['latest_price']:,.0f} VND</p>
                        <p style="margin:3px 0">📊 {row['price_change_pct']:+.2f}%</p>
                        <p style="margin:3px 0">📈 KL: {row['volume_growth']:+.1f}%</p>
                    </div>
                    """, unsafe_allow_html=True)

            st.markdown("---\n### 📋 Danh Sách Đầy Đủ")

            disp = pd.DataFrame({
                'Hạng': range(1, len(df_filt) + 1),
                'Mã': df_filt['symbol'],
                'Ngành': df_filt['Ngành'],
                'Điểm': df_filt['score'].astype(int),
                'Giá': df_filt['latest_price'].apply(lambda x: f"{x:,.0f}"),
                'Thay đổi (%)': df_filt['price_change_pct'].apply(lambda x: f"{x:+.2f}%"),
                'KL (%)': df_filt['volume_growth'].apply(lambda x: f"{x:+.1f}%"),
                'Xu hướng': df_filt['price_change_pct'].apply(lambda x: '🟢 Tăng' if x > 0 else '🔴 Giảm')
            })

            st.dataframe(disp, use_container_width=True, height=450, hide_index=True)

            csv = disp.to_csv(index=False, encoding='utf-8-sig')
            st.download_button("📥 Tải CSV", csv, f"top_picks_{datetime.now():%Y%m%d}.csv",
                               "text/csv", use_container_width=True)
        else:
            st.warning(f"⚠️ Không có cổ phiếu nào đạt điểm ≥ {min_score}")
    else:
        st.info("👈 Vui lòng phân tích dòng tiền trước")

with tab3:
    st.subheader("📊 Chi Tiết Từng Mã")

    if 'df_stocks' in st.session_state:
        df_stk = st.session_state['df_stocks']

        c1, c2 = st.columns(2)
        sec = c1.selectbox("🏢 Chọn ngành", list(SECTORS_STOCKS.keys()))
        avail = [s for s in SECTORS_STOCKS[sec] if s in df_stk['symbol'].values]

        if avail:
            sym = c2.selectbox("📈 Chọn mã", avail)
            info = df_stk[df_stk['symbol'] == sym].iloc[0]

            c1, c2 = st.columns([2, 1])
            trend = "🟢" if info['price_change_pct'] > 0 else "🔴"
            c1.markdown(f"## {trend} {sym} - {sec}")
            color = "#00c853" if info['score'] >= 80 else "#ff9800" if info['score'] >= 60 else "#d32f2f"
            c2.markdown(f"<h1 style='text-align:right;color:{color}'>⭐ {int(info['score'])}</h1>",
                        unsafe_allow_html=True)

            st.markdown("---")

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("💰 Giá", f"{info['latest_price']:,.0f} VND", f"{info['price_change_pct']:+.2f}%")
            c2.metric("📊 KL TB", f"{int(info['avg_volume']):,}", f"{info['volume_growth']:+.1f}%")
            c3.metric("💸 Dòng ròng", f"{info['net_flow']:,.2f} tỷ")
            c4.metric("📈 Xu hướng", "Tăng giá" if info['price_change_pct'] > 0 else "Giảm giá")

            st.markdown("---")

            c1, c2 = st.columns(2)
            with c1:
                st.markdown("### 💰 Dòng Tiền")
                st.dataframe(pd.DataFrame({
                    'Chỉ số': ['Dòng vào', 'Dòng ra', 'Dòng ròng'],
                    'Giá trị': [f"{info['money_in']:,.2f} tỷ", f"{info['money_out']:,.2f} tỷ",
                                f"{info['net_flow']:,.2f} tỷ"]
                }), hide_index=True, use_container_width=True)

            with c2:
                st.markdown("### 📊 Đánh Giá")
                st.dataframe(pd.DataFrame({
                    'Tiêu chí': ['Điểm tổng', 'Thay đổi giá', 'Tăng KL', 'Dòng tiền'],
                    'Giá trị': [f"{int(info['score'])}/100", f"{info['price_change_pct']:+.2f}%",
                                f"{info['volume_growth']:+.1f}%",
                                "Tích cực" if info['net_flow'] > 0 else "Tiêu cực"]
                }), hide_index=True, use_container_width=True)

            st.markdown("### 📝 Nhận Xét Tự Động")
            comments = []
            if info['score'] >= 80:
                comments.append("✅ Điểm tiềm năng cao, đáng quan tâm")
            elif info['score'] >= 60:
                comments.append("⚠️ Điểm khá, cần theo dõi thêm")
            else:
                comments.append("❌ Điểm thấp, cẩn trọng khi đầu tư")

            if info['price_change_pct'] > 5:
                comments.append("📈 Giá tăng mạnh trong kỳ")
            elif info['price_change_pct'] > 0:
                comments.append("📊 Giá tăng nhẹ")
            else:
                comments.append("📉 Giá giảm trong kỳ")

            if info['volume_growth'] > 20:
                comments.append("💪 Khối lượng giao dịch tăng tốt")
            elif info['volume_growth'] < -20:
                comments.append("⚠️ Khối lượng giao dịch giảm")

            if info['net_flow'] > 0:
                comments.append("💰 Dòng tiền ròng dương - Tích cực")
            else:
                comments.append("💸 Dòng tiền ròng âm - Cần cẩn trọng")

            for c in comments:
                st.info(c)
        else:
            c2.warning("Không có dữ liệu cho ngành này")