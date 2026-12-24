'use strict';

const Sequelize = require("sequelize");
const {
  Holding,
  QuoteForHolding
} = require('./models');

// Same read-only integer-cent subset as PortfolioRead. No quote memoization.
async function portfolio(actor) {
  const holdings = await Holding.findAll({
    where: {
      account_id: actor
    }
  });
  const rows = [];
  let total_basis_cents = 0;
  let total_value_cents = 0;
  const quoteforholdings_hdu9 = await QuoteForHolding.findAll({
    where: {
      holding_id: holdings.map(data => data.id),
      owner_id: actor
    }
  });
  for (let i = 0; i < holdings.length; i++) {
    const quotes = quoteforholdings_hdu9.filter(x => x.holding_id === holdings[i].id);
    if (quotes.length !== 1) throw new Error('Holding must reference one quote');
    const holding = holdings[i];
    const quote = quotes[0];
    if (quote.symbol !== holding.quote_symbol) throw new Error('Quote foreign key mismatch');
    rows.push({
      holding_id: holding.holding_id,
      quantity: holding.quantity,
      purchase_price_cents: holding.purchase_price_cents,
      purchase_date: holding.purchase_date,
      symbol: quote.symbol,
      company_name: quote.company_name,
      price_cents: quote.price_cents,
      open_cents: quote.open_cents,
      low_cents: quote.low_cents,
      high_cents: quote.high_cents,
      change_cents: quote.change_cents,
      volume: quote.volume
    });
    total_basis_cents += holding.quantity * holding.purchase_price_cents;
    total_value_cents += holding.quantity * quote.price_cents;
  }
  return {
    rows,
    total_basis_cents,
    total_value_cents,
    total_gain_cents: total_value_cents - total_basis_cents
  };
}
module.exports = {
  portfolio
};