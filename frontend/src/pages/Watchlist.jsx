import { useEffect, useState } from 'react';
import {
  ArrowLeft,
  ArrowUpRight,
  BarChart2,
  Bookmark,
  Check,
  Edit3,
  Eye,
  EyeOff,
  FolderPlus,
  LoaderCircle,
  Plus,
  Search,
  Trash2,
  X,
} from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Link, useNavigate } from 'react-router-dom';
import api from '../services/api';
import StartResearchModal from '../components/StartResearchModal';
import WatchlistComparisonPanel from '../components/WatchlistComparisonPanel';

const MARKETS = ['NASDAQ', 'NYSE', 'NSE', 'BSE'];

export default function Watchlist() {
  const [watchlists, setWatchlists] = useState([]);
  // Starts unselected (Requirement 9: Show only watchlist cards initially!)
  const [openedId, setOpenedId] = useState('');
  const [quotes, setQuotes] = useState({});
  const [preference, setPreference] = useState({ default_analysis_period: '1 Year', default_market: 'NASDAQ' });
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState('');

  // Create / rename / delete watchlist controls
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newWatchlistName, setNewWatchlistName] = useState('');
  const [editingId, setEditingId] = useState('');
  const [editName, setEditName] = useState('');
  const [confirmDeleteId, setConfirmDeleteId] = useState('');

  // Add company to opened watchlist
  const [addQuery, setAddQuery] = useState('');
  const [addMarket, setAddMarket] = useState('NASDAQ');
  const [addResults, setAddResults] = useState([]);
  const [searchingStock, setSearchingStock] = useState(false);

  // Compare Watchlist panel toggle
  const [showComparePanel, setShowComparePanel] = useState(false);

  const [researchTarget, setResearchTarget] = useState(null);

  const navigate = useNavigate();

  const openedWatchlist = watchlists.find((wl) => wl.id === openedId) || null;
  const items = openedWatchlist?.items || [];

  const loadQuotesForItems = async (stocks) => {
    if (!stocks || stocks.length === 0) return;
    const quoteResults = await Promise.all(
      stocks.map(async (stock) => {
        try {
          const { data } = await api.get('/stocks/quote', {
            params: { ticker: stock.ticker, market: stock.market },
          });
          return [`${stock.ticker}-${stock.market}`, data];
        } catch {
          return [`${stock.ticker}-${stock.market}`, null];
        }
      })
    );
    setQuotes((prev) => ({ ...prev, ...Object.fromEntries(quoteResults) }));
  };

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const [{ data: wlGroups }, { data: preferences }] = await Promise.all([
        api.get('/watchlists'),
        api.get('/preferences'),
      ]);
      setWatchlists(wlGroups || []);
      setPreference(preferences);
      setAddMarket(preferences.default_market || 'NASDAQ');
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to load your watchlists.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (openedWatchlist?.items?.length) {
      const missing = openedWatchlist.items.filter(
        (s) => quotes[`${s.ticker}-${s.market}`] === undefined
      );
      if (missing.length) {
        loadQuotesForItems(missing);
      }
    }
  }, [openedId]);

  const handleOpenWatchlist = (wlId) => {
    setOpenedId(wlId);
    setConfirmDeleteId('');
    setEditingId('');
    setShowComparePanel(false);
    setAddResults([]);
    setNotice('');
  };

  const handleBackToOverview = () => {
    setOpenedId('');
    setShowComparePanel(false);
    setAddResults([]);
    setConfirmDeleteId('');
  };

  const handleCreateWatchlist = async (e) => {
    e.preventDefault();
    const trimmed = newWatchlistName.trim();
    if (!trimmed) return;
    setBusy('create-wl');
    setError('');
    setNotice('');
    try {
      const { data } = await api.post('/watchlists', { name: trimmed });
      setWatchlists((prev) => [...prev, data]);
      setNewWatchlistName('');
      setShowCreateForm(false);
      setNotice(`Watchlist "${data.name}" created.`);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to create watchlist.');
    } finally {
      setBusy('');
    }
  };

  const handleRenameWatchlist = async (e) => {
    e.preventDefault();
    const trimmed = editName.trim();
    if (!trimmed || !editingId) return;
    setBusy(`rename-${editingId}`);
    setError('');
    setNotice('');
    try {
      const { data } = await api.put(`/watchlists/${editingId}`, { name: trimmed });
      setWatchlists((prev) => prev.map((w) => (w.id === editingId ? data : w)));
      setEditingId('');
      setEditName('');
      setNotice(`Watchlist renamed to "${data.name}".`);
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to rename watchlist.');
    } finally {
      setBusy('');
    }
  };

  const handleDeleteWatchlist = async (wlId) => {
    setBusy(`delete-wl-${wlId}`);
    setError('');
    setNotice('');
    try {
      await api.delete(`/watchlists/${wlId}`);
      setWatchlists((prev) => prev.filter((w) => w.id !== wlId));
      setConfirmDeleteId('');
      if (openedId === wlId) {
        handleBackToOverview();
      }
      setNotice('Watchlist deleted.');
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to delete watchlist.');
    } finally {
      setBusy('');
    }
  };

  const handleSearchAdd = async (e) => {
    e.preventDefault();
    if (!addQuery.trim()) return;
    setSearchingStock(true);
    setError('');
    try {
      const { data } = await api.get('/stocks/search', {
        params: { q: addQuery.trim(), market: addMarket },
      });
      setAddResults((data.results || []).slice(0, 6));
      if (!data.results?.length) {
        setNotice(`No matching companies found for "${addQuery.trim()}" on ${addMarket}.`);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to search companies.');
    } finally {
      setSearchingStock(false);
    }
  };

  const handleAddCompanyToWatchlist = async (stock) => {
    if (!openedWatchlist) return;
    setBusy(`add-${stock.ticker}-${stock.market}`);
    setError('');
    setNotice('');
    try {
      const { data } = await api.post(`/watchlists/${openedWatchlist.id}/stocks`, {
        ticker: stock.ticker,
        company_name: stock.company_name,
        market: stock.market,
        provider_symbol: stock.provider_symbol,
      });
      setWatchlists((prev) =>
        prev.map((w) =>
          w.id === openedWatchlist.id
            ? { ...w, stock_count: w.stock_count + 1, items: [data, ...(w.items || [])] }
            : w
        )
      );
      setNotice(`${stock.ticker} added to "${openedWatchlist.name}".`);
      loadQuotesForItems([data]);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not add company to watchlist.');
    } finally {
      setBusy('');
    }
  };

  const removeStock = async (stockId) => {
    if (!openedWatchlist) return;
    setBusy(String(stockId));
    setError('');
    setNotice('');
    try {
      await api.delete(`/watchlists/${openedWatchlist.id}/stocks/${stockId}`);
      setWatchlists((prev) =>
        prev.map((w) =>
          w.id === openedWatchlist.id
            ? {
                ...w,
                stock_count: Math.max(0, w.stock_count - 1),
                items: (w.items || []).filter((item) => item.id !== stockId),
              }
            : w
        )
      );
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to remove stock.');
    } finally {
      setBusy('');
    }
  };

  const toggleCompanyVisibility = (keyId) => {
    setHiddenCompareKeys((prev) => ({ ...prev, [keyId]: !prev[keyId] }));
  };

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">PORTFOLIO ORGANIZATION</div>
          <h1>{openedWatchlist ? openedWatchlist.name : 'Watchlists'}</h1>
          <p>
            {openedWatchlist
              ? `${items.length} ${items.length === 1 ? 'company' : 'companies'} saved inside this watchlist.`
              : 'Select a watchlist card to manage its saved companies or create a new watchlist.'}
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          {!openedWatchlist ? (
            <button
              type="button"
              className="primary-btn compact"
              onClick={() => setShowCreateForm((v) => !v)}
            >
              <FolderPlus size={16} /> Create New Watchlist
            </button>
          ) : (
            <>
              <button
                type="button"
                className="subtle-btn compact"
                onClick={handleBackToOverview}
              >
                <ArrowLeft size={15} /> Back to Watchlists
              </button>
              <button
                type="button"
                className={showComparePanel ? 'primary-btn compact' : 'subtle-btn compact'}
                onClick={() => setShowComparePanel((v) => !v)}
              >
                <BarChart2 size={15} /> {showComparePanel ? 'Hide Watchlist View' : 'View Watchlist'}
              </button>
            </>
          )}
        </div>
      </div>

      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}

      {/* Create New Watchlist Inline Form (Overview Mode) */}
      {!openedWatchlist && showCreateForm && (
        <section className="surface-card wl-create-panel">
          <form className="wl-inline-form" onSubmit={handleCreateWatchlist}>
            <input
              type="text"
              placeholder="New watchlist name (e.g. Long-Term Investments, Technology Stocks)…"
              value={newWatchlistName}
              onChange={(e) => setNewWatchlistName(e.target.value)}
              maxLength={100}
              required
            />
            <button className="primary-btn compact" disabled={busy === 'create-wl' || !newWatchlistName.trim()}>
              {busy === 'create-wl' ? <LoaderCircle className="spin" size={14} /> : <Plus size={14} />} Create
            </button>
            <button type="button" className="subtle-btn compact" onClick={() => setShowCreateForm(false)}>
              Cancel
            </button>
          </form>
        </section>
      )}

      {/* INITIAL LAYOUT: WATCHLIST OVERVIEW CARDS ONLY */}
      {loading ? (
        <div className="search-empty">
          <LoaderCircle className="spin" size={24} />
          <p>Loading your watchlists…</p>
        </div>
      ) : !openedWatchlist ? (
        watchlists.length === 0 ? (
          <div className="search-empty">
            <div className="empty-icon"><Bookmark size={23} /></div>
            <b>No watchlists yet</b>
            <p>Create your first watchlist to organize tracked stocks.</p>
            <button className="primary-btn compact" onClick={() => setShowCreateForm(true)}>
              <FolderPlus size={15} /> Create New Watchlist
            </button>
          </div>
        ) : (
          <>
            <div className="wl-cards-grid">
              {watchlists.map((wl) => (
                <article
                  key={wl.id}
                  className="surface-card wl-group-card"
                  onClick={() => handleOpenWatchlist(wl.id)}
                >
                  <div className="wl-group-card-top">
                    <div className="stat-icon violet"><Bookmark size={17} /></div>
                    <div className="wl-card-btns" onClick={(e) => e.stopPropagation()}>
                      <button
                        type="button"
                        className="icon-button"
                        title="Rename watchlist"
                        onClick={() => {
                          setEditingId(wl.id);
                          setEditName(wl.name);
                          setConfirmDeleteId('');
                        }}
                      >
                        <Edit3 size={14} />
                      </button>
                      <button
                        type="button"
                        className="icon-button danger"
                        title="Delete watchlist"
                        onClick={() => setConfirmDeleteId(wl.id)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>

                  {editingId === wl.id ? (
                    <form
                      className="wl-rename-form"
                      style={{ marginTop: 12 }}
                      onSubmit={handleRenameWatchlist}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <input
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        maxLength={100}
                        autoFocus
                      />
                      <button className="primary-btn compact" disabled={busy === `rename-${wl.id}`}>
                        <Check size={14} />
                      </button>
                      <button type="button" className="subtle-btn compact" onClick={() => setEditingId('')}>
                        <X size={14} />
                      </button>
                    </form>
                  ) : (
                    <>
                      <h3 className="wl-group-name">{wl.name}</h3>
                      <div className="wl-group-count">
                        <strong>{wl.stock_count}</strong> {wl.stock_count === 1 ? 'company' : 'companies'}
                      </div>
                    </>
                  )}
                </article>
              ))}
            </div>

            {confirmDeleteId && (
              <div className="alert error wl-delete-confirm">
                <span>
                  Delete watchlist <strong>{watchlists.find((w) => w.id === confirmDeleteId)?.name}</strong> and its saved companies?
                </span>
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    className="primary-btn compact"
                    style={{ background: '#dc2626' }}
                    onClick={() => handleDeleteWatchlist(confirmDeleteId)}
                    disabled={busy === `delete-wl-${confirmDeleteId}`}
                  >
                    Confirm Delete
                  </button>
                  <button className="subtle-btn compact" onClick={() => setConfirmDeleteId('')}>
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </>
        )
      ) : (
        /* OPENED WATCHLIST DETAIL & COMPARISON VIEW */
        <div>
          {/* Normalized Comparison Panel (only shown when user clicks Compare Watchlist inside opened watchlist) */}
          {showComparePanel && (
            <div style={{ marginBottom: 18 }}>
              <WatchlistComparisonPanel
                initialWatchlistId={openedWatchlist.id}
                lockWatchlist
                defaultPeriod={preference.default_analysis_period || '6 Months'}
                closeLabel="Close Comparison"
                onClose={() => setShowComparePanel(false)}
              />
            </div>
          )}

          {/* Add Company Bar Inside Opened Watchlist */}
          <section className="surface-card wl-add-company-panel">
            <div className="wl-add-header">
              <h3>Add companies to &quot;{openedWatchlist.name}&quot;</h3>
              <span className="muted-caption">Search NSE, BSE, NASDAQ, or NYSE listings directly.</span>
            </div>
            <form className="wl-add-form" onSubmit={handleSearchAdd}>
              <div className="search-input-wrap" style={{ flex: 1 }}>
                <Search size={16} />
                <input
                  value={addQuery}
                  onChange={(e) => setAddQuery(e.target.value)}
                  placeholder="Search company or ticker (e.g. AAPL, MSFT, INFY, TCS)…"
                />
              </div>
              <select value={addMarket} onChange={(e) => setAddMarket(e.target.value)}>
                {MARKETS.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
              <button className="primary-btn compact" disabled={searchingStock || !addQuery.trim()}>
                {searchingStock ? <LoaderCircle className="spin" size={14} /> : <Search size={14} />} Search
              </button>
            </form>

            {addResults.length > 0 && (
              <div className="wl-quick-results">
                {addResults.map((res) => {
                  const alreadyInList = items.some(
                    (it) => it.ticker === res.ticker && it.market === res.market
                  );
                  return (
                    <div className="wl-quick-chip" key={`${res.ticker}-${res.market}`}>
                      <div>
                        <strong>{res.ticker}</strong> <span className="market-tag">{res.market}</span>
                        <small>{res.company_name}</small>
                      </div>
                      <button
                        className={alreadyInList ? 'subtle-btn compact' : 'primary-btn compact'}
                        disabled={alreadyInList || busy === `add-${res.ticker}-${res.market}`}
                        onClick={() => handleAddCompanyToWatchlist(res)}
                      >
                        {alreadyInList ? 'Added' : <><Plus size={13} /> Add</>}
                      </button>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Saved Companies inside Opened Watchlist */}
          {items.length === 0 ? (
            <div className="search-empty">
              <div className="empty-icon"><Bookmark size={23} /></div>
              <b>&quot;{openedWatchlist.name}&quot; has no companies yet</b>
              <p>Use the search box above or browse Stock Search to add companies.</p>
              <Link to="/search" className="subtle-btn">Search stocks <ArrowUpRight size={15} /></Link>
            </div>
          ) : (
            <div className="watch-grid">
              {items.map((stock) => {
                const quote = quotes[`${stock.ticker}-${stock.market}`];
                return (
                  <article className="watch-card" key={stock.id}>
                    <div className="watch-card-top">
                      <div
                        className="ticker-avatar large cursor-pointer"
                        onClick={() => navigate(`/stocks/${stock.market}/${stock.ticker}`)}
                      >
                        {stock.ticker.slice(0, 2)}
                      </div>
                      <button
                        className="icon-button danger"
                        title="Remove from watchlist"
                        onClick={() => removeStock(stock.id)}
                        disabled={busy === String(stock.id)}
                      >
                        {busy === String(stock.id) ? <LoaderCircle className="spin" size={16} /> : <Trash2 size={16} />}
                      </button>
                    </div>
                    <h3
                      className="cursor-pointer company-title-link"
                      onClick={() => navigate(`/stocks/${stock.market}/${stock.ticker}`)}
                    >
                      {stock.company_name}
                    </h3>
                    <div className="watch-meta">
                      <b
                        className="cursor-pointer"
                        onClick={() => navigate(`/stocks/${stock.market}/${stock.ticker}`)}
                      >
                        {stock.ticker}
                      </b>
                      <span>{stock.market}</span>
                    </div>
                    <div className="watch-quote">
                      {quote?.price == null
                        ? 'Live quote unavailable'
                        : `${quote.currency || ''} ${Number(quote.price).toLocaleString(undefined, { maximumFractionDigits: 2 })}`}
                      {quote?.change_percent != null && (
                        <em className={quote.change_percent < 0 ? 'negative' : ''}>
                          {Number(quote.change_percent).toFixed(2)}%
                        </em>
                      )}
                    </div>
                    <div className="watch-date">Saved {new Date(stock.created_at).toLocaleDateString()}</div>
                    <div className="result-actions" style={{ marginTop: '14px', paddingTop: '10px' }}>
                      <button
                        className="subtle-btn"
                        style={{ flex: 1 }}
                        onClick={() => navigate(`/stocks/${stock.market}/${stock.ticker}`)}
                      >
                        View Details
                      </button>
                      <button
                        className="primary-btn compact"
                        style={{ flex: 1 }}
                        onClick={() => setResearchTarget(stock)}
                      >
                        <ArrowUpRight size={14} /> Start Research
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      )}

      {researchTarget && (
        <StartResearchModal
          stock={researchTarget}
          defaultPeriod={preference.default_analysis_period}
          onClose={() => setResearchTarget(null)}
          onStarted={(task, agents) => {
            setResearchTarget(null);
            const dest = agents.length === 1 ? `/research/${task.id}/${agents[0]}` : `/research/${task.id}`;
            navigate(dest, { state: { from: '/history' } });
          }}
        />
      )}
    </>
  );
}
