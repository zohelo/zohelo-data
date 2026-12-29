# Persons in this platform

This page says which data about persons we hold, and what to do when a person asks about them. A request arrives by the
private way of [the security page](../.github/SECURITY.md).

## What is kept about persons

| What | Where | How long | Why |
|---|---|---|---|
| Accounts of readers: the mail address | The sign-in rule at Cloudflare Access and the secret `PORTAL_SIGNIN_ALLOWED_EMAILS` of the portal | Until the account is taken off the list | Only named persons may open the portal |
| Record of sign-ins: account, time, address of the internet, country | Cloudflare Access | As long as the plan at Cloudflare keeps it; we make no copy | To see refused attempts |
| Persons in the data, by source | The fields that [the list of persons](../ops/access/persons.yaml) keeps for each source | As long as the source is used | The reason stands in the same list, for each source |
| Saved queries, history, open tabs and look | The browser of the reader; it never reaches us | Until the reader deletes it | The portal opens as the reader left it |

## A person asks about their data

1. Make sure who asks. Ask only for what is needed to find the data, and do not keep it afterwards.
2. Look through each of the four rows above. For persons in the data, search the tables of the sources that the list of
   persons names.
3. Write down for yourself the field and the source of each place where the person stands.
4. Correct or remove the data where it is removed for good. For persons in the data: name the field in
   [the list of persons](../ops/access/persons.yaml), then make the tables of this source again. For a reader: take the
   account off `PORTAL_SIGNIN_ALLOWED_EMAILS` and start the workflow "Deploy portal".
5. When the source has a second copy: move the pack that holds the file, and its index, to the bin, in the folder of the
   second copy in Google Drive. Empty the bin. The next weekly run makes a new pack without the file.
6. Send the answer. It says which data is kept, from which source, why and how long. Who asks to see the data gets a copy
   of it.
7. Answer within one month of the request (article 12 of the GDPR).
8. Write down the day of the request and the day of the answer, without the name.
