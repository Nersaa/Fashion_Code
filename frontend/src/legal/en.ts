import type { LegalTexts } from "./types";

export const en: LegalTexts = {
  ui: {
    updated: "Last changed: {date}",
    basis: "Legal basis",
    summary: "In short",
    contents: "Contents",
    related: "Other documents",
    pendingNotice:
      "The seller's details will appear here once the sole trader (ФОП) is registered. Until then the highlighted places are pending.",
    pending: {
      seller: "the stylist as a sole trader (details to be added)",
      taxId: "to be added",
      address: "to be added",
      email: "the contact address shown on the site",
    },
  },

  terms: {
    updated: "2026-12-25",
    title: "Public offer",
    lead: "The agreement for access to the closed Telegram channel, the stylist's services and the digital products of {brand}.",
    numbered: true,
    summary: [
      "When you buy a subscription, a service or a product on the site or in our Telegram bot, you enter into an agreement with {seller} on the terms of this offer.",
      "The Smart subscription renews automatically every month. You can cancel it at any time in your account; the channel stays open until the end of the paid period.",
      "The subscription and digital products open right away and aren't refunded. A one-off service can be cancelled within 14 days while it hasn't been provided. Personal: 70% back within the first 24 hours after payment, 50% within the next 24 hours.",
      "The channel's materials are the author's work: they can't be forwarded, copied or passed on to anyone.",
    ],
    basis: ["Civil Code of Ukraine, Art. 633, 641, 642", "Law of Ukraine “On Electronic Commerce”"],
    intro: [
      "This document is a public offer. It is addressed to every person with full legal capacity who wishes to buy a subscription, a service or a digital product of {brand}.",
      "By paying for an order you accept all terms of this offer in full and without reservation. This is how the agreement is concluded. No separate paper contract is signed.",
    ],
    sections: [
      {
        id: "terms",
        title: "Definitions",
        body: [
          "The offer uses these terms:",
          [
            "Provider — {seller}, tax number {taxId}, address: {address}. The Provider personally provides the stylist's services and publishes the materials.",
            "Client — a person aged 18 or over with full legal capacity who has accepted the offer.",
            "Site — the website of {brand}, where purchases are made and the personal account is.",
            "Bot — the project's Telegram bot: it links a Telegram account to the account on the Site, gives a personal link to the Channel and takes payments.",
            "Channel — the closed Telegram channel where the Provider publishes original materials for subscribers.",
            "Subscription — paid access to the Channel for a paid period, renewed automatically.",
            "Service — Personal (full wardrobe styling with shopping together) or a one-off service of the stylist described on the Site.",
            "Digital product — a test, a guide or other material in electronic form.",
            "Account — the part of the Site that shows purchases, how long access lasts and the button to cancel the subscription.",
          ],
        ],
      },
      {
        id: "subject",
        title: "Subject of the agreement",
        body: [
          "For a fee, the Provider gives the Client what they chose on the Site or in the Bot: access to the Channel by Subscription, a Service or a Digital product. The Client pays for it on the terms of this offer.",
          "What each plan, service and product includes, its price and its term are stated on its page on the Site and on its card in the Bot. These descriptions are part of the offer.",
          "The Provider may update the Channel's materials and formats while keeping the essence of the plan.",
        ],
      },
      {
        id: "payment",
        title: "Ordering and payment",
        basis: ["Law of Ukraine “On Consumer Rights Protection”, Art. 13(3)"],
        body: [
          "To buy, the Client creates an account on the Site (email and password) or uses the Bot linked to that account.",
          "Before paying, the Client reads the offer, the Refund rules and the Privacy policy and confirms consent by ticking a box. The text of the consent and the time it was given are kept with the order.",
          "Payment is made by bank card, Apple Pay or Google Pay through the plata by mono payment service (JSC Universal Bank). Card details are entered on the bank's page; the Provider neither receives nor stores them.",
          "Prices are in euros. The bank may charge the amount in hryvnias or in the card's currency at its own rate at the time of payment; the final amount is shown on the payment page.",
          "An order is paid, and the agreement concluded, once the bank has confirmed the payment. Right after that the Client gets a confirmation by email: what was bought, the amount, the date, the text of their consent and links to the offer and the Refund rules.",
          "The Provider may change prices. A new price doesn't affect a period already paid. Subscribers are told about a higher subscription price at least 7 days before the next charge.",
        ],
      },
      {
        id: "subscription",
        title: "Subscription and access to the Channel",
        body: [
          "After paying, the Client presses “Get the link in Telegram” on the Site or in the Bot. The Bot links their Telegram account to the account on the Site and gives a personal link to join the Channel.",
          "The link works only for the Client's own Telegram account. It may not be passed on; other people may not be let into the Channel, and one Subscription may not be shared.",
          "The Subscription renews automatically: at the start of each new period the bank charges its price to the card used for the first payment. The date of the next charge is shown in the account.",
          "The Client may cancel the Subscription at any time in the account. Charges stop, and access to the Channel lasts until the end of the period already paid.",
          "If a renewal charge fails, access stays open for 3 more days. If no payment arrives, the Bot removes the Client from the Channel and explains how to come back.",
          "The Subscription counts as provided once the link to join the Channel has been given, whatever amount of material the Client has viewed.",
        ],
      },
      {
        id: "services",
        title: "Personal and one-off services",
        body: [
          "After payment the Provider contacts the Client in Telegram, WhatsApp or by email, usually within two working days, and agrees on the format, the date and what is needed from the Client: a questionnaire, photos, sizes.",
          "If the Client doesn't get in touch or doesn't send what is needed for a long time, the service's dates move accordingly.",
          "Meetings and shopping together in person take place by arrangement. Travel and the purchases themselves aren't included in the price unless agreed otherwise.",
          "The Provider's recommendations are an expert opinion on style. The Client decides what to buy and wear.",
        ],
      },
      {
        id: "digital",
        title: "Digital products",
        body: [
          "A digital product is available right after payment. “Coming soon” means the product isn't on sale yet.",
          "A digital product is for the Client's personal use.",
          "The style test is taken once per purchase: until the result is opened, the answers can be changed. The result is style advice, not a psychological assessment.",
        ],
      },
      {
        id: "refunds",
        title: "Refunds",
        basis: ["Law of Ukraine “On Consumer Rights Protection”, Art. 12(4) and 13", "Civil Code of Ukraine, Art. 907"],
        body: [
          "The agreement is made at a distance, so the Client may cancel it within 14 days, with the exceptions set by law and described below.",
          "The Subscription and Digital products are provided electronically right after payment at the Client's request, as the confirmation states. After that the 14-day right to cancel no longer applies, so the payment isn't refunded. Cancelling the Subscription in the account stops future charges.",
          "The Client may cancel a one-off Service within 14 days of payment. If the stylist hasn't started yet, the money is refunded in full; if she has, the price less the part already done is refunded. A service fully provided before cancelling isn't refunded. After 14 days there is no refund, but the date can be moved.",
          "For Personal the parties agree on this way of ending the agreement: if the Client cancels within 24 hours after payment, 70% of the price is refunded; within the next 24 hours, 50%. The part kept covers preparation and the stylist's booked time. There is no refund after that.",
          "If the Provider can't provide a paid service through their own fault, or a payment went through by mistake (twice, or because of a technical fault), the money is refunded in full.",
          "Money is refunded no later than 30 days after the Client gives notice of cancelling.",
          "How to make a request and how long a refund takes is described in the Refund rules, which are part of this offer.",
        ],
      },
      {
        id: "rights",
        title: "Rights and obligations",
        body: [
          "The Provider undertakes:",
          [
            "to provide the access, service or product as described on the Site;",
            "to handle the Client's personal data with care, as set out in the Privacy policy;",
            "to announce changes to the offer in advance.",
          ],
          "The Provider may:",
          [
            "remove the Client from the Channel for breaking the rules in section 9, without a refund for the current period;",
            "pause the Site or the Bot for maintenance;",
            "refuse service in case of bad-faith behaviour, such as an attempt to avoid payment.",
          ],
          "The Client undertakes:",
          [
            "to give accurate details and keep the password secret;",
            "to follow the Channel's rules and not to pass access to others;",
            "to respect the Provider's copyright.",
          ],
          "The Client may:",
          [
            "cancel the Subscription in the account at any time;",
            "get answers to questions about the purchase and the services;",
            "ask for a refund in the cases described in the Refund rules.",
          ],
        ],
      },
      {
        id: "channel",
        title: "Channel rules",
        body: [
          "The Channel has a few simple rules:",
          [
            "be respectful to the Provider and other members;",
            "don't forward, copy, record or publish the Channel's materials;",
            "don't post ads or links without the Provider's consent;",
            "one account, one person.",
          ],
          "For a breach, the Provider may remove the Client from the Channel without refunding the current period.",
        ],
      },
      {
        id: "copyright",
        title: "Copyright",
        body: [
          "The materials of the Channel, the Site and the Digital products — texts, edits, looks, photos, videos and methods — belong to the Provider or are used by them lawfully.",
          "The Client may use them personally for as long as access lasts. Copying, publishing, selling or passing them to others without the Provider's written consent isn't allowed.",
          "Brand names and the pieces in the edits belong to their owners. Links lead to third-party shops, which set their own prices, stock and terms of sale.",
        ],
      },
      {
        id: "liability",
        title: "Liability",
        body: [
          "The Provider's recommendations don't guarantee a particular result: it depends on the Client's own decisions and actions. Unmet expectations alone don't mean the service was poorly provided.",
          "The Provider isn't liable for failures of Telegram, the bank, internet providers or third-party shops.",
          "Neither party is liable for failing to perform because of force majeure, including martial law, air-raid alerts and power or communication outages. In such cases the Provider reschedules the services.",
          "The Provider's liability is limited to the amount the Client paid for the order concerned, unless the law requires otherwise.",
        ],
      },
      {
        id: "data",
        title: "Personal data",
        body: [
          "Which data is collected and how it is protected is described in the Privacy policy. By accepting the offer, the Client confirms they have read it.",
        ],
      },
      {
        id: "changes",
        title: "Changes and disputes",
        body: [
          "The Provider may change the offer. A new version is published on the Site with its date and applies to orders placed after publication. For an active Subscription it applies from the next period; a Client who disagrees may cancel the Subscription.",
          "Claims are accepted at {email}. The answer comes within 14 days.",
          "Disputes are settled by negotiation and, failing that, in court under the law of Ukraine. A Client from the European Union keeps the mandatory rights given by the law of their country.",
          "If any provision of the offer turns out to be invalid, the rest remains in force.",
        ],
      },
      {
        id: "seller",
        title: "Provider details",
        body: [["{seller}", "Tax number (РНОКПП): {taxId}", "Address: {address}", "Email: {email}"]],
      },
    ],
  },

  privacy: {
    updated: "2026-12-25",
    title: "Privacy policy",
    lead: "What data the {brand} site and Telegram bot collect, why, for how long, and what you can do about it.",
    summary: [
      "We collect only what is needed for your account, payments and access to the channel: email, purchases, Telegram ID.",
      "Only the bank sees your card details. There are no advertising or analytics trackers on the site.",
      "We don't sell data or pass it on for advertising.",
      "You can see, correct or delete your data: write to {email}.",
    ],
    intro: [
      "We follow the Law of Ukraine “On Personal Data Protection” and, for visitors from the European Union, the EU General Data Protection Regulation (GDPR).",
    ],
    sections: [
      {
        id: "controller",
        title: "Who is responsible for your data",
        body: [
          "The data controller is {seller}, tax number {taxId}, address: {address}. Write to {email} with any question about your data.",
        ],
      },
      {
        id: "collect",
        title: "What we collect",
        body: [
          [
            "Account: email and password. The password is stored only as a hash; we can't see it.",
            "Purchases: what was bought and when, the amount, the status of the payment and subscription, the bank's payment number, and the consent you ticked before paying with its time.",
            "Telegram: account ID, username, bot language, the dates you joined and left the channel. This exists only if you linked your Telegram to the account yourself.",
            "For services: how the stylist can reach you (a Telegram or WhatsApp username or phone number) and what you give her yourself, such as a questionnaire, photos, sizes and wishes.",
            "The style test: your answers and the result. The stylist sees them to take them into account in her advice.",
            "Correspondence: emails and messages you send us.",
            "Clicks on links to pieces: which link a signed-in user opened and when. It shows the stylist which edits are useful.",
            "Technical data: IP address, browser and request time in the server logs; the cookies the site can't work without (see “Cookies”).",
          ],
        ],
      },
      {
        id: "not-collect",
        title: "What we don't collect",
        body: [
          "Your card number, expiry date and CVV are entered on the bank's page and never reach us; we only receive the result of the payment.",
          "The site has no advertising pixels, Google Analytics or similar trackers.",
        ],
      },
      {
        id: "purposes",
        title: "Why, and on what legal basis",
        body: [
          [
            "Creating your account, taking payment, opening the channel and providing services: performance of the contract (the public offer).",
            "Counting the result of the style test and matching looks to it: performance of the contract. The style type is worked out automatically, by simply counting the answers, and doesn't affect prices or access.",
            "Keeping payment records for accounting and tax: a legal obligation.",
            "Protecting the site and accounts from break-ins and fraud: legitimate interest.",
            "Counting link clicks to improve the edits: legitimate interest.",
            "Emails about news and offers: only with your separate consent, which you can withdraw at any time.",
          ],
        ],
      },
      {
        id: "recipients",
        title: "Who receives the data",
        body: [
          "We don't sell data or pass it on for advertising. Only the stylist and the project's administrator have access to it. Some data is processed by services the project can't work without:",
          [
            "JSC Universal Bank (monobank, plata by mono): payments and subscriptions;",
            "Telegram: the closed channel and the bot;",
            "WhatsApp: if you chose it for the stylist to reach you;",
            "the hosting provider: the server running the site and the database, and the storage for encrypted backups;",
            "the email service: service emails, such as confirming your address, receipts and password resets.",
          ],
          "We disclose data to authorities only when the law or a court order requires it.",
        ],
      },
      {
        id: "abroad",
        title: "Transfers abroad",
        body: [
          "Telegram and some technical services process data outside Ukraine. We choose services that protect data and, for users in the EU, rely on the transfer mechanisms provided by the GDPR.",
        ],
      },
      {
        id: "retention",
        title: "How long we keep data",
        body: [
          [
            "Account: as long as it exists. You can delete it yourself on your account page: the data is erased at once, except for payment records.",
            "Payment records: 3 years after payment, as Ukrainian tax law requires. After the account is deleted they are kept without your email.",
            "The Telegram link: as long as the account is linked to the bot; it is deleted together with the account.",
            "Your contact for the stylist: 12 months after paying for a service. Material for services (questionnaire, photos): until the service ends and 6 months after, so the stylist can answer questions; earlier on request.",
            "Answers and the result of the style test: as long as the account exists; earlier on request.",
            "Link clicks: 12 months, then only in anonymised form.",
            "Unpaid orders: 30 days.",
            "Server logs: up to 30 days.",
            "Backups: up to 3 months, encrypted. Deleted data disappears from them as old copies are replaced by new ones.",
          ],
        ],
      },
      {
        id: "security",
        title: "How we protect data",
        body: [
          "The site works only over HTTPS, passwords are stored as hashes, the bank's payment notifications are checked by their digital signature, and closed materials open only for people with access. Only the stylist and the administrator can enter the admin area.",
          "No protection is a hundred percent, so use a strong password and never share it. If you think your account has been broken into, write to us right away.",
        ],
      },
      {
        id: "rights",
        title: "Your rights",
        body: [
          "You can:",
          [
            "find out what data we hold about you and get a copy;",
            "correct inaccurate data;",
            "delete your data or account unless the law obliges us to keep it;",
            "restrict or object to processing;",
            "receive your data in a machine-readable format;",
            "withdraw consent where processing is based on it.",
          ],
          "You can delete your account yourself on your account page. For a copy of your data or anything else, write to {email} from the address linked to your account; we reply within 30 days. You can also complain to the Ukrainian Parliament Commissioner for Human Rights or, if you live in the EU, to your country's data protection authority.",
        ],
      },
      {
        id: "children",
        title: "Children",
        body: [
          "The site and the channel are meant for adults. We don't knowingly collect data from anyone under 18. If a child has given us their data, write to us and we will delete it.",
        ],
      },
      {
        id: "changes",
        title: "Changes to this policy",
        body: [
          "We may update this policy. A new version is published on this page with a new date; we tell users about significant changes by email or in the bot.",
        ],
      },
      {
        id: "contacts",
        title: "Contact",
        body: [["{seller}", "Address: {address}", "Email: {email}"]],
      },
    ],
  },

  refunds: {
    updated: "2026-12-18",
    title: "Refund rules",
    lead: "When money is refunded and how to ask for it. These rules are part of the public offer.",
    summary: [
      "The Smart subscription and digital products open right away and aren't refunded.",
      "A one-off service can be cancelled within 14 days of payment: before work starts, you get it all back. Personal: 70% within the first 24 hours, 50% within the next 24 hours.",
      "If money was charged by mistake, or we couldn't provide a service through our own fault, we refund it all.",
    ],
    intro: [],
    sections: [
      {
        id: "subscription",
        title: "Smart subscription",
        basis: ["Law of Ukraine “On Consumer Rights Protection”, Art. 13(5)(1)"],
        body: [
          "The subscription opens the closed channel right after payment: you ask for that when you tick the consent box, and the confirmation email says so too. After that the 14-day right to cancel no longer applies, so a paid period isn't refunded, in full or in part.",
          "You can cancel at any time: Account → Cancel subscription. There are no further charges, and the channel stays open until the end of the paid period. If a renewal has already gone through, that period isn't refunded either, but it becomes the last one.",
        ],
      },
      {
        id: "personal",
        title: "Personal: wardrobe styling with shopping",
        basis: ["Civil Code of Ukraine, Art. 907"],
        body: [
          "Personal has its own terms, agreed in the offer:",
          [
            "within 24 hours after payment, we refund 70% of the price;",
            "24 to 48 hours after payment, we refund 50%;",
            "after 48 hours, there is no refund.",
          ],
          "Time runs from the moment the bank confirmed the payment to the moment we receive your request. The part kept covers work already started: preparation, the questionnaire and the stylist's booked time.",
        ],
      },
      {
        id: "services",
        title: "One-off services",
        basis: ["Law of Ukraine “On Consumer Rights Protection”, Art. 13(4)"],
        body: [
          "A piece check, an event outfit, a wardrobe review, a consultation, a season capsule, a gift certificate and other one-off services. You can cancel them within 14 days of payment:",
          [
            "before the stylist starts, we refund everything;",
            "once work has started, we refund the price less the part already done;",
            "once the service is fully provided, there is no refund.",
          ],
          "After 14 days there is no refund. If you need to move the date or time, write to us and we'll arrange it.",
        ],
      },
      {
        id: "digital",
        title: "Digital products",
        basis: ["Law of Ukraine “On Consumer Rights Protection”, Art. 13(5)(1)"],
        body: [
          "Tests, guides and other digital products open right after payment at your request, so, like the subscription, they aren't refunded. If a product doesn't open because of an error on our side, we'll fix it or refund you.",
        ],
      },
      {
        id: "full",
        title: "When we refund everything",
        body: [
          [
            "the money was charged twice or because of a technical error;",
            "the stylist can't provide a paid service through their own fault and another date doesn't suit you.",
          ],
        ],
      },
      {
        id: "how",
        title: "How to ask for a refund",
        basis: ["Law of Ukraine “On Consumer Rights Protection”, Art. 12(4)"],
        body: [
          [
            "Write to {email} from the address linked to your account.",
            "Say what you paid for and when, and why you're asking.",
            "We reply within 3 working days.",
          ],
          "Money goes back only to the card used for the payment, through plata by mono, no later than 30 days after your request. How long it takes to arrive depends on the bank that issued the card. If the payment was charged in hryvnias, the refund is in hryvnias.",
        ],
      },
    ],
  },
};
