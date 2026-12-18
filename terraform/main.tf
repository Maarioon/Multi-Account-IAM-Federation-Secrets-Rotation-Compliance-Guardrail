provider "aws" {
  region = "us-east-1"
}

data "aws_caller_identity" "me" {}

variable "alert_email" {
  type    = string
  default = "security@example.com"
}

resource "aws_kms_key" "secrets" {
  description         = "secrets encryption"
  enable_key_rotation = true
}

resource "aws_secretsmanager_secret" "db" {
  name       = "app/db"
  kms_key_id = aws_kms_key.secrets.arn
}

resource "aws_sns_topic" "security" {
  name = "iam-change-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.security.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

resource "aws_cloudwatch_event_rule" "iam_changes" {
  name = "iam-policy-changes"
  event_pattern = jsonencode({
    source        = ["aws.iam"]
    "detail-type" = ["AWS API Call via CloudTrail"]
    detail = {
      eventName = ["PutRolePolicy", "AttachRolePolicy", "CreateAccessKey", "PutUserPolicy"]
    }
  })
}

resource "aws_cloudwatch_event_target" "alert" {
  rule = aws_cloudwatch_event_rule.iam_changes.name
  arn  = aws_sns_topic.security.arn
}

data "aws_iam_policy_document" "topic" {
  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.security.arn]
    principals {
      type        = "Service"
      identifiers = ["events.amazonaws.com"]
    }
  }
}

resource "aws_sns_topic_policy" "security" {
  arn    = aws_sns_topic.security.arn
  policy = data.aws_iam_policy_document.topic.json
}
