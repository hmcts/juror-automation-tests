Feature: [Feature name]

  Scenario Outline: [Behavior under test]
    Given [Starting condition]
    When [Action] with "<input>"
    Then [Observable result] is "<expected_result>"

    Examples:
      | input     | expected_result     |
      | [Input 1] | [Expected result 1] |
      | [Input 2] | [Expected result 2] |
