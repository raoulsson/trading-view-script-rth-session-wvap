# Changelog

## 2026.12.06-1649

- **Skip weekends** (Display, on by default): Asia, Europe and New York sessions run only on
  occurrences that open Monday to Friday in their own timezone. Switch it off for a 24/7 symbol.
- **Follow cash calendar** (NY Session, on by default): the New York VWAP is drawn only while a
  reference symbol, default `AMEX:SPY`, has its regular session, so it skips exchange holidays and
  stops at early closes.
- **Session VWAP days back** (Display, default 0 = all history): limits how far back the three
  session VWAPs are drawn. The Daily VWAP is not limited.
- The chart title carries the version stamp again.
- The new statements pass TradingView's Pine validator in isolation. The whole script has not
  been compiled or seen on a chart yet.

## 2026.11.19-2142

- Keep the short title as `RTH Session VWAP`; TradingView appends the saved script version to the
  chart legend automatically. This displays one `29.0` suffix.
- Retain all four main VWAP and label defaults as enabled. Remove and re-add an existing chart
  instance to initialize it with current defaults when TradingView preserves its previous inputs.

## 2026.11.19-2133

- Confirmed the saved script's four main VWAP and label defaults are enabled. Existing chart
  instances can retain their saved input values after a source update; remove and re-add the
  indicator to initialize it with the current defaults.

## 2026.11.19-1235

- Set the default Asia session to 08:00–17:00 Asia/Tokyo, following the common NQ futures window
  from Globex reopen toward the London open. Updated the custom-hours default and described the
  one-hour manual adjustment for US daylight saving time.
- Enabled Daily, Asia, Europe, and New York VWAPs by default, along with each main VWAP value label.
  Standard-deviation bands remain off by default.
- Synced the Pine source with the current reset and plot-order fixes, including session occurrence
  resets on session-only charts and Daily VWAP initialization on the first loaded bar.
- Updated the README to describe the presets, visible defaults, and Asia-hours convention.
- TradingView's Pine validator accepts the source with no errors or warnings. The saved chart
  instance has not yet been visually checked after applying it.
