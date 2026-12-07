Feature: JS-1334

  @JurorTransformation
  Scenario Outline: DBD 3rd party responders to receive letters when there is no juror email

    Given I am on "Public" "<environment>"

    Given a bureau owned pool is created with jurors
      | court |juror_number  | pool_number	| att_date_weeks_in_future	| owner |
      | 431   |<juror_number>| <pool_number>| 5				            | 400	|

    And juror "<juror_number>" has "LAST_NAME" as "<last_name>" new schema
    And juror "<juror_number>" has "POSTCODE" as "<postcode>" new schema
    And I update "<juror_number>" to set them up for digital by default

    Then I see "Reply to a jury summons" on the page

    And I set the radio button to "I am replying for someone else"
    And I press the "Continue" button
    Then I see "Their juror details" on the page

	#Juror Log In
    When I set "9-digit juror number" to "<juror_number>"
    When I set "Juror last name" to "<last_name>"
    When I set "Juror postcode" to "<postcode>"
    And I press the "Continue" button

    And I determine whether this is a Digital By Default response and select the correct action

    Then I see "What is your name?" on the page

	#3rd Party Name
    When I see "Your Details" on the page
    When I set "First name" to "FirstNameA"
    And I set "Last name" to "LastNameB"
    And I press the "Continue" button
    Then I see "Your relationship to the person" on the page

	#Relationship to juror
    When I see "Your Details" on the page
    And I set "How do you know the person you're replying for?" to "Friend"
    And I press the "Continue" button
    Then I see "Your contact information" on the page

	#3rd Party Contact
    When I see "Your Details" on the page
    And I check the "By phone (UK Numbers only)" checkbox
    And I see "Provide a UK phone number that we can use to reach you between 9am and 5pm, Monday to Friday." on the page
    And I set "Main phone" to "0207 821 1818"
    And I check the "By email" checkbox
    And I set "Enter your email address" to "<email>"
    And I set "Enter your email address again" to "<email>"

    And I press the "Continue" button

	#Why Replying
    Then I see "Why are you replying for the other person?" on the page
    When I set the radio button to "The person is not here"
    And I press the "Continue" button
    Then I see "Is the name we have for them correct?" on the page

	#Check juror name
    When I see "Juror Details" on the page
    And I choose the "Yes" radio button
    And I press the "Continue" button

	#Check juror address
    Then I see "Is this their address?" on the page

    And I choose the "Yes" radio button
    And I press the "Continue" button
    Then I see "Give the date of birth for the person you're replying for" on the page

	#DoB
    And I set "Day" to "01"
    And I set "Month" to "01"
    And I set "Year" to "1980"
    And I press the "Continue" button
    Then I see "We might need to get in touch with the person to ask them more questions or give them information about their jury service" on the page

	#Contacting the juror
    And I set the radio button to "Use the phone number that you have already given to contact you"
    And I set the radio button to "Use the email address that you have already given to contact you"

    And I press the "Continue" button

	#Qualify for jury service
    When I see "Confirm if the person is eligible for jury service" on the page
    And I press the "Continue" button

	#Residency
    Then I see "Have they lived in the UK, Channel Islands or Isle of Man for more than five consecutive years, since their 13th birthday?" on the page
    When I see "Eligibility" on the page
    And I choose the "Yes" radio button
    And I press the "Continue" button

	#CJS no
    Then I see "Has the person you're replying for worked in the criminal justice system in the last 5 years?" on the page

    When I choose the "No" radio button
    And I press the "Continue" button

	#Bail
    Then I see "Is the person currently on bail for a criminal offence?" on the page
    And I choose the "No" radio button
    And I press the "Continue" button

	#Convictions
    Then I see "Has the person been found guilty of a criminal offence?" on the page
    When I choose the "No" radio button
    And I press the "Continue" button

	#Mental Health Sectioned
    Then I see "Is the person you're replying for being detained, looked after or treated under the Mental Health Act?" on the page
    And I choose the "No" radio button
    And I press the "Continue" button

	#Mental Health Capacity
    Then I see "Has it been decided that the person you're replying for 'lacks mental capacity'?" on the page
    And I choose the "No" radio button
    And I press the "Continue" button

	#The person can attend
    Then I see "Check your start date" on the page
    Then I set the radio button to "Yes, they can start on"
    And  I press the "Continue" button

	#RA no
    Then I see "Will the person you're replying for need help when they're at the court?" on the page

    When I choose the "No" radio button
    And I press the "Continue" button
    Then I see "Check your answers now" on the page

	#Check your answers
    When I check the "The answers I have given for the person I'm replying for are true as far as I know." checkbox

	#When I press the "Submit" button
    And I press the "Submit" button

    Then I see "We have sent an email to say you have replied to this jury summons." on the page

    Given I am on "Bureau" "<environment>"
    And I log in as "MODTESTBUREAU"

    And I search for juror "<juror_number>"
    And I click on the "Summons reply" link
    And I click on the "View summons reply" link
    When I select "Mark as responded" from Process reply
    And I check the "Mark juror as 'responded'" checkbox
    And I press the "Confirm" button
    Then I see "Completed" on the page

    When I click on the "View juror's record" link
    And I click on the "Juror details" link
    Then I see "Paper" in the same row as "Communication preference"

    Examples:
      | juror_number	| last_name			| postcode	| email           	| pool_number	| email                 | environment |
      | 043100182		| LNAMETWOSIXZERO	| BN7 1AA	| email@outlook.com	| 431300167		| thirdemail@email.com  | test        |

  @JurorTransformation
  Scenario Outline: DBD 3rd party responses to receive email when there is a juror email provided

    Given I am on "Public" "<environment>"

    Given a bureau owned pool is created with jurors
      | court |juror_number  | pool_number	| att_date_weeks_in_future	| owner |
      | 431   |<juror_number>| <pool_number>| 5				            | 400	|

    And juror "<juror_number>" has "LAST_NAME" as "<last_name>" new schema
    And juror "<juror_number>" has "POSTCODE" as "<postcode>" new schema
    And I update "<juror_number>" to set them up for digital by default

    Then I see "Reply to a jury summons" on the page

    And I set the radio button to "I am replying for someone else"
    And I press the "Continue" button
    Then I see "Their juror details" on the page

	#Juror Log In
    When I set "9-digit juror number" to "<juror_number>"
    When I set "Juror last name" to "<last_name>"
    When I set "Juror postcode" to "<postcode>"
    And I press the "Continue" button

    And I determine whether this is a Digital By Default response and select the correct action

    Then I see "What is your name?" on the page

	#3rd Party Name
    When I see "Your Details" on the page
    When I set "First name" to "FirstNameA"
    And I set "Last name" to "LastNameB"
    And I press the "Continue" button
    Then I see "Your relationship to the person" on the page

	#Relationship to juror
    When I see "Your Details" on the page
    And I set "How do you know the person you're replying for?" to "Friend"
    And I press the "Continue" button
    Then I see "Your contact information" on the page

	#3rd Party Contact
    When I see "Your Details" on the page
    And I check the "By phone (UK Numbers only)" checkbox
    And I see "Provide a UK phone number that we can use to reach you between 9am and 5pm, Monday to Friday." on the page
    And I set "Main phone" to "0207 821 1818"
    And I check the "By email" checkbox
    And I set "Enter your email address" to "<email>"
    And I set "Enter your email address again" to "<email>"

    And I press the "Continue" button

	#Why Replying
    Then I see "Why are you replying for the other person?" on the page
    When I set the radio button to "The person is not here"
    And I press the "Continue" button
    Then I see "Is the name we have for them correct?" on the page

	#Check juror name
    When I see "Juror Details" on the page
    And I choose the "Yes" radio button
    And I press the "Continue" button

	#Check juror address
    Then I see "Is this their address?" on the page

    And I choose the "Yes" radio button
    And I press the "Continue" button
    Then I see "Give the date of birth for the person you're replying for" on the page

	#DoB
    And I set "Day" to "01"
    And I set "Month" to "01"
    And I set "Year" to "1980"
    And I press the "Continue" button
    Then I see "We might need to get in touch with the person to ask them more questions or give them information about their jury service" on the page

	#Contacting the juror
    And I set the radio button to "Use the phone number that you have already given to contact you"
    And I set the radio button to "Give a different email address for the juror"

    When I set "Enter email address" to "<email_juror>"
    And I set "Enter the email address again" to "<email_juror>"

    And I press the "Continue" button

	#Qualify for jury service
    When I see "Confirm if the person is eligible for jury service" on the page
    And I press the "Continue" button

	#Residency
    Then I see "Have they lived in the UK, Channel Islands or Isle of Man for more than five consecutive years, since their 13th birthday?" on the page
    When I see "Eligibility" on the page
    And I choose the "Yes" radio button
    And I press the "Continue" button

	#CJS no
    Then I see "Has the person you're replying for worked in the criminal justice system in the last 5 years?" on the page

    When I choose the "No" radio button
    And I press the "Continue" button

	#Bail
    Then I see "Is the person currently on bail for a criminal offence?" on the page
    And I choose the "No" radio button
    And I press the "Continue" button

	#Convictions
    Then I see "Has the person been found guilty of a criminal offence?" on the page
    When I choose the "No" radio button
    And I press the "Continue" button

	#Mental Health Sectioned
    Then I see "Is the person you're replying for being detained, looked after or treated under the Mental Health Act?" on the page
    And I choose the "No" radio button
    And I press the "Continue" button

	#Mental Health Capacity
    Then I see "Has it been decided that the person you're replying for 'lacks mental capacity'?" on the page
    And I choose the "No" radio button
    And I press the "Continue" button

	#The person can attend
    Then I see "Check your start date" on the page
    Then I set the radio button to "Yes, they can start on"
    And  I press the "Continue" button

	#RA no
    Then I see "Will the person you're replying for need help when they're at the court?" on the page

    When I choose the "No" radio button
    And I press the "Continue" button
    Then I see "Check your answers now" on the page

	#Check your answers
    When I check the "The answers I have given for the person I'm replying for are true as far as I know." checkbox

	#When I press the "Submit" button
    And I press the "Submit" button

    Then I see "We have sent an email to say you have replied to this jury summons." on the page

    Given I am on "Bureau" "<environment>"
    And I log in as "MODTESTBUREAU"

    And I search for juror "<juror_number>"
    And I click on the "Summons reply" link
    And I click on the "View summons reply" link
    When I select "Mark as responded" from Process reply
    And I check the "Mark juror as 'responded'" checkbox
    And I press the "Confirm" button
    Then I see "Completed" on the page

    When I click on the "View juror's record" link
    And I click on the "Juror details" link
    Then I see "Digital" in the same row as "Communication preference"

    Examples:
      | juror_number	| last_name			| postcode	| email           	| pool_number	| email                 | email_juror     | environment |
      | 043100183		| LNAMETWOSIXZERO	| BN7 1AA	| email@outlook.com	| 431300168		| thirdemail@email.com  | juror@email.com | test        |