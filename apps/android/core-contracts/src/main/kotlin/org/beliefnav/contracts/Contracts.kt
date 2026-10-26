package org.beliefnav.contracts

import kotlinx.serialization.KSerializer
import org.beliefnav.contracts.api.BuildingInfo
import org.beliefnav.contracts.api.FeedbackRequest
import org.beliefnav.contracts.api.HealthResponse
import org.beliefnav.contracts.api.LocalizeMeta
import org.beliefnav.contracts.api.LocalizeResponse
import org.beliefnav.contracts.api.LocationCode
import org.beliefnav.contracts.api.MapVersionConflict
import org.beliefnav.contracts.api.NeedRequest
import org.beliefnav.contracts.api.NeedResponse
import org.beliefnav.contracts.api.VerifyMeta
import org.beliefnav.contracts.api.VerifyResponse
import org.beliefnav.contracts.belief.BeliefSummary
import org.beliefnav.contracts.capture.Annotation
import org.beliefnav.contracts.capture.CaptureFrame
import org.beliefnav.contracts.capture.CaptureSession
import org.beliefnav.contracts.capture.CaptureSummary
import org.beliefnav.contracts.capture.ClockSample
import org.beliefnav.contracts.capture.DeviceSample
import org.beliefnav.contracts.capture.WifiScan
import org.beliefnav.contracts.eventlog.Event
import org.beliefnav.contracts.map.BundleManifest
import org.beliefnav.contracts.map.ClientCalibration
import org.beliefnav.contracts.map.FloorRaster
import org.beliefnav.contracts.map.MapManifest
import org.beliefnav.contracts.map.NavGraph
import org.beliefnav.contracts.map.PublicPlaceSet
import org.beliefnav.contracts.map.SceneGraph
import org.beliefnav.contracts.map.TextAnchorSet
import org.beliefnav.contracts.map.ViewSignatureSet
import org.beliefnav.contracts.map.WifiFingerprintSet
import org.beliefnav.contracts.study.StudySession

/**
 * Every top-level contract by (family, model name), as in
 * `beliefnav_core.schemas.REGISTRY` and `schemas/<family>/v1/<model>.schema.json`.
 */
object Contracts {
    val SERIALIZERS: Map<Pair<String, String>, KSerializer<*>> =
        mapOf(
            ("api" to "LocalizeMeta") to LocalizeMeta.serializer(),
            ("api" to "LocalizeResponse") to LocalizeResponse.serializer(),
            ("api" to "NeedRequest") to NeedRequest.serializer(),
            ("api" to "NeedResponse") to NeedResponse.serializer(),
            ("api" to "VerifyMeta") to VerifyMeta.serializer(),
            ("api" to "VerifyResponse") to VerifyResponse.serializer(),
            ("api" to "MapVersionConflict") to MapVersionConflict.serializer(),
            ("api" to "HealthResponse") to HealthResponse.serializer(),
            ("api" to "BuildingInfo") to BuildingInfo.serializer(),
            ("api" to "LocationCode") to LocationCode.serializer(),
            ("api" to "FeedbackRequest") to FeedbackRequest.serializer(),
            ("belief" to "BeliefSummary") to BeliefSummary.serializer(),
            ("map" to "NavGraph") to NavGraph.serializer(),
            ("map" to "SceneGraph") to SceneGraph.serializer(),
            ("map" to "TextAnchorSet") to TextAnchorSet.serializer(),
            ("map" to "ViewSignatureSet") to ViewSignatureSet.serializer(),
            ("map" to "FloorRaster") to FloorRaster.serializer(),
            ("map" to "PublicPlaceSet") to PublicPlaceSet.serializer(),
            ("map" to "ClientCalibration") to ClientCalibration.serializer(),
            ("map" to "MapManifest") to MapManifest.serializer(),
            ("map" to "BundleManifest") to BundleManifest.serializer(),
            ("map" to "WifiFingerprintSet") to WifiFingerprintSet.serializer(),
            ("eventlog" to "Event") to Event.serializer(),
            ("capture" to "CaptureSession") to CaptureSession.serializer(),
            ("capture" to "CaptureFrame") to CaptureFrame.serializer(),
            ("capture" to "WifiScan") to WifiScan.serializer(),
            ("capture" to "Annotation") to Annotation.serializer(),
            ("capture" to "ClockSample") to ClockSample.serializer(),
            ("capture" to "DeviceSample") to DeviceSample.serializer(),
            ("capture" to "CaptureSummary") to CaptureSummary.serializer(),
            ("study" to "StudySession") to StudySession.serializer(),
        )
}
