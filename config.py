# Verified Textbooks — settings
# Change the brand name here and it changes everywhere in the app.
BRAND_NAME = "Verified Textbooks"

# The site fee, in whole dollars. The buyer pays the book price plus
# this fee on every sale, and the seller gets the full book price.
# Change this one number and the fee changes everywhere: order
# totals, the pay page, and the fee shown on every listing.
SITE_FEE_DOLLARS = 5

# Stripe payment link. Leave it empty until the Stripe account is set
# up. When it is set, paste the Stripe Payment Link between the quotes
# and the Pay button will send buyers straight to Stripe to pay.
# While it is empty the pay page says payment setup is in progress
# and the order is still saved.
STRIPE_PAYMENT_LINK = ""

# A listing goes quiet if the seller has not confirmed it is still
# available for this many days. The daily checker hides it until the
# seller confirms it again.
STALE_AFTER_DAYS = 30
