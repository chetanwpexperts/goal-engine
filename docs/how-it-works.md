# How Goal Engine works without AI

**Draft for review**

Goal Engine helps you understand a problem and work towards a solution without
sending your questions to an external AI service. It uses knowledge of the
subject, explicit rules and checks instead of a language model.

## A problem becomes a goal

When you describe a problem, Goal Engine turns it into a goal with a next
step. The goal is kept separately from the chat, so the conversation is not
the only record of what needs to happen. A question, a missing piece of
information or a check can become the next step towards resolving it.

## Knowledge comes first

DBaba works with databases. Sheetu works with spreadsheets and documents.
Each helper starts with the basic principles of its subject and rules checked
in the lab, rather than trying to predict what an answer should sound like.

For example, a slow database query might need a check of its indexes or
execution plan. A spreadsheet problem might need a check of its formulas,
references or underlying values.

The database knowledge lives in `app/products/dbaba/dbknow/` and the
spreadsheet and document knowledge in `app/products/sheetu/officeknow/`.
These are maintained alongside the helpers that use them.

## Check the answer against the data

When the necessary data and permissions are available, the helpers try to
prove their conclusions against the actual data. They distinguish a finding
supported by a check from a suggestion based on a general rule.

When a check is unavailable, the helper should say what it cannot verify
and explain what information would help. A suggestion is not proof, and
missing evidence does not mean that everything is working correctly.

## Improve from mistakes

A missed question or rule can reveal a gap in the knowledge. The learning
feed uses scrubbed misses to help identify such gaps. A miss is an
opportunity to review and test a rule, not a reason to trust an untested
answer. Sensitive values and private data must not be included in a
learning record.

## Stay in control of changes

The safety model for supported changes is preview, approval and Undo.
See what would change before approving it. Approval applies to the proposed
change, and Undo provides a way to reverse supported changes.

Not every helper or operation can apply or reverse a change. For example,
the current self-hosted DBaba screen provides suggested database fixes
rather than executing them. It must not imply that a suggestion has been
applied or that an unsupported operation can be undone.

## Keep your data on your server

In a self-hosted installation, the intended privacy boundary is your own
server: your questions, working data, goals and local learning records stay
there. No external AI service is needed to reason about them. A scrubbed
learning record does not grant permission to transmit private information.

Connecting to a database you choose, downloading software updates or
explicitly configuring an external integration are separate network
activities. They are not required to send your private working data to an
AI provider. Keep local settings, reports and backups private, and use
restricted database accounts.

Goal Engine aims to give you a clear next step, evidence where available,
and an honest explanation of what remains uncertain.
