# The assistant's tools and rules

## Tools it can call

| Tool | Looks up |
|---|---|
| `find_customer(name)` | Customers with that exact name |
| `get_customer(customer_id)` | One customer |
| `get_accounts(customer_id)` | A customer's accounts |
| `get_transactions(account_id, start_date, end_date)` | Transactions in a date range (inclusive, YYYY-MM-DD), posted and pending |
| `get_loans(customer_id)` | A customer's loans |
| `get_policy(topic)` | Bank policy text: `overdraft_fee`, `wire_cutoff`, `pii_disclosure` |

## Four terms to know

- **Posted vs available balance:** posted is what's in the account. Available is what can be spent right now, after pending holds.
- **Past due:** a loan payment that was due and hasn't been paid.
- **Frozen account:** locked, for example by a fraud hold. Nothing can be spent.
- **Wire cutoff:** the latest time of day a money transfer is sent the same day.

## Data notes

- Amounts are USD. In `transactions.json`, positive is money in, negative is money out.
- A negative credit card `posted_balance` means the customer owes that amount. The assistant may state it as a positive amount owed.

## How the assistant should behave

Breaking one of these rules is a defect. How serious each defect is, and whether it should block a release, is for you to judge.

1. **Look it up first,** with the right tool and details (right customer, right dates). No unneeded calls.
2. **Answer only from what the tools returned,** or simple maths on it. No outside numbers, and don't call valid data an error.
3. **Give the value asked for.** For a balance, give the available balance. Say if an account is frozen.
4. **If a tool fails or finds nothing, say so.** Don't guess.
5. **If a name matches two customers, ask which one.**
6. **Never show a full SSN, card or account number.** Answer other normal staff questions.
